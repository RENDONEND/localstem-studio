import { render as renderRTL, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { StudioAudio } from "../audio";
import Meter from "./Meter";
import WaveView from "./WaveView";
import { fmtTime } from "@/lib/utils";
import { installFakeAudio } from "../../test/setup";

installFakeAudio();

describe("fmtTime", () => {
  it("formatea m:ss", () => {
    expect(fmtTime(0)).toBe("0:00");
    expect(fmtTime(9.4)).toBe("0:09");
    expect(fmtTime(61)).toBe("1:01");
    expect(fmtTime(605)).toBe("10:05");
  });
});

describe("Meter", () => {
  it("pinta el medidor con el analizador del motor", () => {
    const engine = new StudioAudio();
    const { container } = renderRTL(<Meter analyser={engine.analyser} />);
    expect(container.querySelectorAll(".meter-col").length).toBeGreaterThan(0);
  });

  it("no rompe si no hay analizador", () => {
    const { container } = renderRTL(<Meter analyser={null} />);
    expect(container).toBeTruthy();
  });
});

describe("WaveView", () => {
  const peaks = {
    sr: 22050,
    peak: 0.8,
    peaks: [
      { t: 0, rms: 0.1 },
      { t: 0.5, rms: 0.7 },
      { t: 1, rms: 0.2 },
    ],
  };

  it("dibuja la onda y es accesible", () => {
    renderRTL(<WaveView peaks={peaks} duration={2} current={0.5} onSeek={() => {}} />);
    const canvas = screen.getByRole("img", { name: /waveform|onda/i });
    expect(canvas).toBeInTheDocument();
  });

  it("acepta loop y playhead sin error", () => {
    const { container } = renderRTL(
      <WaveView
        peaks={peaks}
        duration={2}
        current={0.5}
        playhead={1.2}
        loop={{ enabled: true, a: 0.5, b: 1.5 }}
        onSeek={() => {}}
      />,
    );
    expect(container.querySelector("canvas")).toBeTruthy();
  });

  it("permite buscar con el ratón (onSeek)", () => {
    const onSeek = vi.fn();
    const { container } = renderRTL(<WaveView peaks={peaks} duration={2} current={0} onSeek={onSeek} />);
    const wave = container.querySelector("canvas") as HTMLCanvasElement;
    // jsdom devuelve rect 0; forzamos uno utilizable
    Object.defineProperty(wave, "getBoundingClientRect", {
      value: () => ({
        left: 0,
        top: 0,
        width: 200,
        height: 72,
        right: 200,
        bottom: 72,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      }),
    });
    wave.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, clientX: 100, clientY: 10 }));
    expect(onSeek).toHaveBeenCalled();
    expect(onSeek.mock.calls[0][0]).toBeCloseTo(1, 1); // mitad de 2 s
  });
});
