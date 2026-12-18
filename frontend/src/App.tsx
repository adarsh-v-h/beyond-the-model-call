import { Route, Routes } from "react-router";
import { Chat } from "./pages/Chat";
import { Landing } from "./pages/Landing";
import { NotFound } from "./pages/NotFound";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/demo" element={<Chat />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
