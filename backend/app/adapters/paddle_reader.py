import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from huggingface_hub import snapshot_download
from PIL import Image

from app.adapters.paddle_text import Region, keep_regions, to_block
from app.adapters.ports import Block
from app.documents.tables import has_lines

LAYOUT_REPO = "PaddlePaddle/PP-DocLayoutV3_safetensors"
LAYOUT_REVISION = "e4f489dc536556fc1be02b973ba06756e0d4a2ac"
READER_REPO = "mlx-community/PaddleOCR-VL-1.8-bf16"
READER_REVISION = "219fa00947a7e8b1af42acf87fe7ad0ab0c29198"
LAYOUT_MIN_SCORE = 0.4
LAYOUT_IMAGE_SIZE = 800
BOX_SCALE = 1000
CROP_MARGIN = 8
PROMPTS = {"table": "Table Recognition:", "chart": "Chart Recognition:"}
TEXT_PROMPT = "OCR:"
TABLE_MAX_TOKENS = 4096
TEXT_MAX_TOKENS = 1500


def _crop(page: Image.Image, region: Region) -> Image.Image:
    x0, y0, x1, y1 = region.box
    return page.crop(
        (
            max(int(x0 * page.width / BOX_SCALE) - CROP_MARGIN, 0),
            max(int(y0 * page.height / BOX_SCALE) - CROP_MARGIN, 0),
            min(int(x1 * page.width / BOX_SCALE) + CROP_MARGIN, page.width),
            min(int(y1 * page.height / BOX_SCALE) + CROP_MARGIN, page.height),
        )
    )


class PaddleOcrReader:
    def __init__(self, models_dir: Path) -> None:
        self._models_dir = models_dir
        self._thread = ThreadPoolExecutor(max_workers=1)
        self._layout: Any = None
        self._model: Any = None
        self._processor: Any = None

    def read(self, image: np.ndarray) -> list[Block]:
        return self._thread.submit(self._read, image).result()

    def _download(self, repo: str, revision: str) -> Path:
        return Path(snapshot_download(repo, revision=revision, cache_dir=self._models_dir))

    def _load(self) -> None:
        import mlx.core
        import mlx_vlm
        from mlx_vlm.models.pp_doclayout_v3 import Model, ModelConfig

        folder = self._download(LAYOUT_REPO, LAYOUT_REVISION)
        layout = Model(ModelConfig.from_dict(json.loads((folder / "config.json").read_text())))
        weights = Model.sanitize(mlx.core.load(str(folder / "model.safetensors")))
        layout.load_weights(list(weights.items()))
        layout.eval()
        self._model, self._processor = mlx_vlm.load(
            str(self._download(READER_REPO, READER_REVISION))
        )
        self._layout = layout

    def _read(self, image: np.ndarray) -> list[Block]:
        if self._layout is None:
            self._load()
        page = Image.fromarray(image)
        blocks = [self._read_block(page, region) for region in self._find_regions(page)]
        return [block for block in blocks if block is not None]

    def _read_block(self, page: Image.Image, region: Region) -> Block | None:
        block = to_block(region.label, self._read_region(page, region))
        if block is None:
            return None
        table = block.table
        if block.kind == "table":
            table = replace(table, lined=has_lines(np.asarray(_crop(page, region)), table.rows))
        return replace(block, table=table, area=tuple(round(value) for value in region.box))

    def _find_regions(self, page: Image.Image) -> list[Region]:
        found = self._layout.detect(page, conf=LAYOUT_MIN_SCORE, img_size=LAYOUT_IMAGE_SIZE)
        regions = []
        for region in sorted(found, key=lambda region: region["reading_order"]):
            y0, x0, y1, x1 = region["bbox"]
            regions.append(Region(region["label"], (x0, y0, x1, y1), region["score"]))
        return keep_regions(regions)

    def _read_region(self, page: Image.Image, region: Region) -> str:
        if region.label == "image":
            return ""
        from mlx_vlm import generate
        from mlx_vlm.prompt_utils import apply_chat_template

        prompt = apply_chat_template(
            self._processor,
            self._model.config,
            PROMPTS.get(region.label, TEXT_PROMPT),
            num_images=1,
        )
        return generate(
            self._model,
            self._processor,
            prompt,
            image=[_crop(page, region)],
            max_tokens=TABLE_MAX_TOKENS if region.label == "table" else TEXT_MAX_TOKENS,
            temperature=0.0,
        ).text
