import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import WaveformEditor from "../WaveformEditor";

it("formats the edit summary and lets the user remove a named cut", () => {
  const onChange = vi.fn();
  const recipe = {
    start: 0.125,
    end: 2,
    cuts: [{ start: 0.5, end: 1.25 }],
    gain_db: 3,
  };
  render(<WaveformEditor source="" recipe={recipe} onChange={onChange} />);
  expect(screen.getByText("0.13 s – 2.00 s")).toBeInTheDocument();
  expect(screen.getByText("+3 dB")).toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: "Remove cut 0.50 s – 1.25 s" }),
  );
  expect(onChange).toHaveBeenCalledWith({ ...recipe, cuts: [] });
});

it("lets keyboard users select an interior cut and adjust the gain", () => {
  const onChange = vi.fn();
  render(
    <WaveformEditor
      source=""
      recipe={{ start: 0, end: null, cuts: [], gain_db: 0 }}
      onChange={onChange}
    />,
  );
  fireEvent.change(screen.getByLabelText("Selection start (s)"), {
    target: { value: "0.25" },
  });
  fireEvent.change(screen.getByLabelText("Selection end (s)"), {
    target: { value: "0.75" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Cut selection" }));
  expect(onChange).toHaveBeenCalledWith({
    start: 0,
    end: null,
    cuts: [{ start: 0.25, end: 0.75 }],
    gain_db: 0,
  });
  fireEvent.change(screen.getByLabelText("Gain (dB)"), {
    target: { value: "-4" },
  });
  expect(onChange).toHaveBeenLastCalledWith({
    start: 0,
    end: null,
    cuts: [],
    gain_db: -4,
  });
});
