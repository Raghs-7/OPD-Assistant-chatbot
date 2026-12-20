import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { Kiosk } from "../src/features/kiosk/Kiosk";
import * as audioCapture from "../src/features/kiosk/speech/capture";

const button = (name: string) => screen.getByRole("button", { name });
const opening = {
  language: "en",
  text: "What symptoms?",
  field: "symptoms",
  choices: [],
  complete: false,
  urgent: false,
};

async function begin() {
  const user = userEvent.setup();
  const api = vi.fn<typeof fetch>().mockResolvedValueOnce(
    Response.json({
      token: "sample",
      session_ttl_seconds: 120,
      prompt: opening,
    }),
  );
  vi.stubGlobal("fetch", api);
  render(<Kiosk />);
  await user.click(screen.getByRole("checkbox"));
  await user.click(button("Start screening"));
  await screen.findByText(opening.text);
  return { user, api };
}

test("read aloud is opt-in, interrupts playback on send and stops when disabled", async () => {
  const source = { connect: vi.fn(), start: vi.fn(), stop: vi.fn() };
  const close = vi.fn(async () => {});
  vi.stubGlobal(
    "AudioContext",
    class {
      resume = async () => {};
      close = close;
      decodeAudioData = async () => ({});
      createBufferSource = () => source;
    },
  );
  const { user, api } = await begin();
  const audio = () =>
    new Response(new Uint8Array(12), {
      headers: { "Content-Type": "audio/wav" },
    });
  api
    .mockResolvedValueOnce(audio())
    .mockResolvedValueOnce(
      Response.json({
        ...opening,
        field: "duration",
        text: "When did it start?",
      }),
    )
    .mockResolvedValueOnce(audio());
  const speak = button("Read aloud");
  expect(speak).toHaveAttribute("aria-pressed", "false");
  expect(api).toHaveBeenCalledTimes(1);
  await user.click(speak);
  await waitFor(() => expect(source.start).toHaveBeenCalledTimes(1));
  expect(api).toHaveBeenLastCalledWith(
    "/api/v1/speech/synthesize",
    expect.objectContaining({
      method: "POST",
      headers: { Authorization: "Bearer sample" },
      body: undefined,
    }),
  );
  await user.type(screen.getByRole("textbox"), "headache{Enter}");
  await waitFor(() => expect(source.start).toHaveBeenCalledTimes(2));
  expect(source.stop).toHaveBeenCalledTimes(1);
  await user.click(speak);
  expect(source.stop).toHaveBeenCalledTimes(2);
  expect(close).toHaveBeenCalledTimes(1);
  expect(speak).toHaveAttribute("aria-pressed", "false");
});

test("missing speaker and microphone permissions leave the answer editable", async () => {
  const { user, api } = await begin();
  vi.stubGlobal("AudioContext", undefined);
  await user.click(button("Read aloud"));
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Read aloud is unavailable",
  );
  await user.click(button("Record answer"));
  expect(screen.getByRole("alert")).toHaveTextContent("Microphone unavailable");
  await user.type(screen.getByRole("textbox"), "dizziness");
  expect(button("Record answer")).toBeDisabled();
  expect(button("Send answer")).toBeEnabled();
  expect(api).toHaveBeenCalledTimes(1);
});

test("cancelling pending permission releases a late microphone stream without uploading", async () => {
  const { user, api } = await begin();
  let allow!: (value: unknown) => void;
  const pending = new Promise((resolve) => {
    allow = resolve;
  });
  const stop = vi.fn();
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia: () => pending } });
  await user.click(button("Record answer"));
  await user.click(button("Cancel"));
  await act(async () => {
    allow({ getTracks: () => [{ stop }] });
    await pending;
  });
  expect(stop).toHaveBeenCalledTimes(1);
  expect(api).toHaveBeenCalledTimes(1);
  expect(button("Record answer")).toBeEnabled();
});

test("WAV conversion averages channels, clamps sample values and caps at 30 seconds", () => {
  const left = new Float32Array(480010);
  left.set([1, -1, 1, 2, -2]);
  const right = new Float32Array(left);
  right[2] = -1;
  const wav = audioCapture.encodeWav({
    sampleRate: 16000,
    numberOfChannels: 2,
    length: left.length,
    getChannelData: (i: number) => (i === 0 ? left : right),
  } as AudioBuffer);
  const view = new DataView(wav);
  expect(wav.byteLength).toBe(960044);
  expect(view.getUint32(4, true)).toBe(wav.byteLength - 8);
  expect(view.getUint32(40, true)).toBe(960000);
  expect([0, 1, 2, 3, 4].map((i) => view.getInt16(44 + 2 * i, true))).toEqual([
    32767, -32768, 0, 32767, -32768,
  ]);
});

test("a possible emergency in an uncertain transcript displays guidance without auto-submitting", async () => {
  const { user, api } = await begin();
  vi.spyOn(audioCapture, "capture").mockResolvedValueOnce(new ArrayBuffer(128));
  api.mockResolvedValueOnce(
    Response.json({
      text: "",
      language: "en",
      confidence: 0.4,
      repeat: true,
      urgent_message: "Seek emergency care now.",
    }),
  );
  await user.click(button("Record answer"));
  expect(await screen.findByText("Seek emergency care now.")).toBeVisible();
  expect(screen.getByText(/Please repeat/)).toBeVisible();
  expect(screen.getByRole("textbox")).toHaveValue("");
  expect(button("Send answer")).toBeDisabled();
  expect(api).toHaveBeenCalledTimes(2);
});
