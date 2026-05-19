import { Route, Routes } from "react-router-dom";
import GenerateForm from "./pages/GenerateForm";
import Solver from "./pages/Solver";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<GenerateForm />} />
      <Route path="/puzzle/:id" element={<Solver />} />
    </Routes>
  );
}
