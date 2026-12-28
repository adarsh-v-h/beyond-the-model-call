from app.documents.pieces import MAX_PIECE_TOKENS, find_sections, split_sections


def split_text(title, text, count, max_tokens=MAX_PIECE_TOKENS):
    return split_sections(title, find_sections(text), count, max_tokens)
