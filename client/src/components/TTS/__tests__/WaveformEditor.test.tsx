import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import WaveformEditor from "../WaveformEditor";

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
