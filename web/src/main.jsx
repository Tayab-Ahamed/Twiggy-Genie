import React from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

function App() {
  return (
    <main>
      <h1>Twiggy Genie</h1>
      <p>Food ordering assistant — service scaffold is live.</p>
      <p className="status">Task 1 deployment check</p>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
