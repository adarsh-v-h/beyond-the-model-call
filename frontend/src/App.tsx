import { Route, Routes } from "react-router";
import { Documents } from "./pages/admin/Documents";
import { Questions } from "./pages/admin/Questions";
import { Review } from "./pages/admin/Review";
import { Chat } from "./pages/Chat";
import { Landing } from "./pages/Landing";
import { NotFound } from "./pages/NotFound";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/demo" element={<Chat />} />
      <Route path="/admin" element={<Documents />} />
      <Route path="/admin/documents/:id" element={<Review />} />
      <Route path="/admin/questions" element={<Questions />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
