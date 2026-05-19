import { useParams } from "react-router-dom";

export default function Solver() {
  const { id } = useParams<{ id: string }>();
  return <main><h1>Puzzle {id}</h1><p>Solver coming soon.</p></main>;
}
