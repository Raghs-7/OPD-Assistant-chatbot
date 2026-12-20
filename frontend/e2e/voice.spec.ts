import { expect, test } from "@playwright/test";

test("Meera repeats unclear audio and reviews her transcript before sending", async ({
  page,
}) => {
  // Exercise Chromium's actual MediaRecorder and resampler with a synthetic tone.
  // The test never opens the device microphone or sends audio to a server.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "mediaDevices", {
      value: {
        async getUserMedia() {
          const context = new AudioContext();
          const source = context.createOscillator();
          const output = context.createMediaStreamDestination();
          source.connect(output);
          source.start();
          await context.resume();
          const track = output.stream.getAudioTracks()[0]!;
          const stop = track.stop.bind(track);
          track.stop = () => {
            stop();
            source.stop();
            void context.close();
          };
          return output.stream;
        },
      },
    });
  });
  const opening = {
    text: "What symptoms are you experiencing?",
    field: "symptoms",
    choices: [],
    complete: false,
    urgent: false,
    language: "en",
  };
  const draft =
    "I have been feeling dizzy for a few days, and my vision is blurry.";
  const turns: string[] = [];
  let clips = 0;
  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    if (request.method() === "DELETE") return route.fulfill({ status: 204 });
    const path = new URL(request.url()).pathname;
    if (path.endsWith("/sessions")) {
      return route.fulfill({
        status: 201,
        json: { token: "sample", session_ttl_seconds: 120, prompt: opening },
      });
    }
    if (path.endsWith("/speech/transcribe")) {
      expect(request.headers().authorization).toBe("Bearer sample");
      expect(request.headers()["content-type"]).toBe("audio/wav");
      const bytes = request.postDataBuffer()!;
      expect(bytes.toString("ascii", 0, 4)).toBe("RIFF");
      expect(bytes.readUInt16LE(22)).toBe(1);
      expect(bytes.readUInt32LE(24)).toBe(16000);
      expect(bytes.readUInt16LE(34)).toBe(16);
      expect(bytes.readUInt32LE(40)).toBe(bytes.length - 44);
      expect(bytes.length).toBeGreaterThan(44);
      const repeat = ++clips === 1;
      return route.fulfill({
        json: {
          text: repeat ? "" : draft,
          language: "en",
          confidence: repeat ? 0.2 : 0.9,
          repeat,
          urgent_message: null,
        },
      });
    }
    if (path.endsWith("/turns")) {
      turns.push(request.postDataJSON().text);
      return route.fulfill({
        json: {
          ...opening,
          field: "severity",
          text: "Rate your dizziness from 1 to 10.",
        },
      });
    }
    return route.abort();
  });
  await page.setViewportSize({ width: 375, height: 740 });
  await page.goto("/");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Start screening" }).click();
  const answer = page.getByRole("textbox", { name: "Your answer" });
  async function record() {
    await page.getByRole("button", { name: "Record answer" }).click();
    const stop = page.getByRole("button", { name: "Stop recording" });
    await expect(stop).toBeVisible();
    await expect(answer).toHaveAttribute("readonly", "");
    await expect(page.getByText("0:01 / 0:30")).toBeVisible();
    await stop.click();
  }
  await record();
  await expect(page.getByRole("alert")).toContainText("Please repeat");
  await expect(answer).toHaveValue("");
  await record();
  await expect(answer).toHaveValue(draft);
  await expect(page.getByRole("status")).toContainText("Check the transcript");
  expect(turns).toEqual([]);
  const corrected = draft.replace("a few", "three");
  await answer.fill(corrected);
  await page.getByRole("button", { name: "Send answer" }).click();
  await expect(page.getByRole("log")).toContainText("Rate your dizziness");
  expect(turns).toEqual([corrected]);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(375);
});
