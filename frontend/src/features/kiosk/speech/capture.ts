const sampleRate = 16_000;
const maxSeconds = 30;

// Canonical WAV with a 44-byte header and one channel of signed 16-bit PCM.
export function encodeWav(audio: AudioBuffer): ArrayBuffer {
  if (
    audio.sampleRate !== sampleRate ||
    !audio.length ||
    !audio.numberOfChannels
  )
    throw new Error("Unexpected recording format");
  const frames = Math.min(audio.length, sampleRate * maxSeconds);
  const buffer = new ArrayBuffer(44 + frames * 2);
  const view = new DataView(buffer);
  function tag(offset: number, text: string) {
    new Uint8Array(buffer, offset, 4).set(new TextEncoder().encode(text));
  }
  tag(0, "RIFF");
  view.setUint32(4, buffer.byteLength - 8, true);
  tag(8, "WAVE");
  tag(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  tag(36, "data");
  view.setUint32(40, frames * 2, true);
  const channels = Array.from({ length: audio.numberOfChannels }, (_, i) =>
    audio.getChannelData(i),
  );
  for (let i = 0; i < frames; i++) {
    let value = 0;
    for (const channel of channels) value += channel[i]!;
    value = Math.max(-1, Math.min(1, value / channels.length));
    view.setInt16(
      44 + 2 * i,
      Math.round(value * (value < 0 ? 32768 : 32767)),
      true,
    );
  }
  return buffer;
}

// Discard all samples if the user cancels, including while permission is pending.
export async function capture(
  signal: AbortSignal,
  started: (stop: () => void) => void,
) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true },
  });
  let audio: Blob;
  try {
    signal.throwIfAborted();
    const recorder = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    audio = await new Promise<Blob>((resolve, reject) => {
      const stop = () => {
        if (recorder.state !== "inactive") recorder.stop();
      };
      const discard = () => {
        stop();
        reject(new Error("Recording interrupted"));
      };
      recorder.ondataavailable = (event) => chunks.push(event.data);
      recorder.onerror = discard;
      recorder.start();
      const timer = window.setTimeout(stop, maxSeconds * 1000);
      signal.addEventListener("abort", discard, { once: true });
      const [track] = stream.getAudioTracks();
      if (track) track.onended = discard;
      recorder.onstop = () => {
        clearTimeout(timer);
        signal.removeEventListener("abort", discard);
        resolve(new Blob(chunks, { type: recorder.mimeType }));
      };
      started(stop);
    });
  } finally {
    for (const track of stream.getTracks()) track.stop();
  }
  signal.throwIfAborted();
  // Decoding in a fixed-rate offline context handles the browser's native codec
  // and sample rate without uploading device-specific formats or metadata.
  const context = new OfflineAudioContext(1, 1, sampleRate);
  return encodeWav(await context.decodeAudioData(await audio.arrayBuffer()));
}
