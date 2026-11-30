const SAMPLE_RATE = 16000;
const MAX_SECONDS = 30;
const MAX_RECORDING_BYTES = 4 * 1024 * 1024;

export function encodeWav(samples) {
  const length = Math.min(samples.length, SAMPLE_RATE * MAX_SECONDS);
  const buffer = new ArrayBuffer(44 + length * 2);
  const header = new DataView(buffer);
  const text = (offset, value) => {
    for (const [index, char] of [...value].entries()) header.setUint8(offset + index, char.charCodeAt(0));
  };
  text(0, 'RIFF');
  header.setUint32(4, 36 + length * 2, true);
  text(8, 'WAVE');
  text(12, 'fmt ');
  header.setUint32(16, 16, true);
  header.setUint16(20, 1, true);
  header.setUint16(22, 1, true);
  header.setUint32(24, SAMPLE_RATE, true);
  header.setUint32(28, SAMPLE_RATE * 2, true);
  header.setUint16(32, 2, true);
  header.setUint16(34, 16, true);
  text(36, 'data');
  header.setUint32(40, length * 2, true);
  for (let i = 0; i < length; i += 1) {
    const sample = Math.max(-1, Math.min(1, samples[i]));
    header.setInt16(44 + i * 2, Math.round(sample < 0 ? sample * 32768 : sample * 32767), true);
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

export function canRecordAudio() {
  return !!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder &&
    window.AudioContext && window.OfflineAudioContext);
}

async function toWav(recording, signal) {
  signal.throwIfAborted();
  const decoder = new AudioContext();
  try {
    const audio = await decoder.decodeAudioData(await recording.arrayBuffer());
    signal.throwIfAborted();
    const length = Math.min(SAMPLE_RATE * MAX_SECONDS, Math.floor(audio.duration * SAMPLE_RATE));
    if (!length) return null;
    const resampler = new OfflineAudioContext(1, length, SAMPLE_RATE);
    const source = resampler.createBufferSource();
    source.buffer = audio;
    source.connect(resampler.destination);
    source.start();
    const result = await resampler.startRendering();
    signal.throwIfAborted();
    return encodeWav(result.getChannelData(0));
  } finally {
    await decoder.close();
  }
}

export async function recordWav(signal) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 }, video: false });
  const stopTracks = () => stream.getTracks().forEach((track) => track.stop());
  if (signal.aborted) {
    stopTracks();
    signal.throwIfAborted();
  }
  let recorder;
  try {
    recorder = new MediaRecorder(stream, { audioBitsPerSecond: 64000 });
  } catch (error) {
    stopTracks();
    throw error;
  }
  let timer;
  let bytes = 0;
  let tooLarge = false;
  const chunks = [];
  const stop = () => {
    if (recorder.state !== 'inactive') recorder.stop();
    stopTracks();
  };
  const result = new Promise((resolve, reject) => {
    const finish = () => {
      window.clearTimeout(timer);
      signal.removeEventListener('abort', stop);
      stopTracks();
    };
    recorder.ondataavailable = ({ data }) => {
      bytes += data.size;
      if (bytes > MAX_RECORDING_BYTES) {
        tooLarge = true;
        stop();
      } else if (data.size) {
        chunks.push(data);
      }
    };
    recorder.onerror = () => {
      finish();
      reject(new Error('Recording failed'));
    };
    recorder.onstop = () => {
      finish();
      if (signal.aborted) return reject(signal.reason);
      if (tooLarge) return reject(new Error('Recording exceeded the buffer limit'));
      if (!chunks.length) return resolve(null);
      resolve(toWav(new Blob(chunks, { type: recorder.mimeType }), signal));
    };
    try {
      recorder.start(250);
      signal.addEventListener('abort', stop, { once: true });
      timer = window.setTimeout(stop, 29_500);
    } catch (error) {
      finish();
      reject(error);
    }
  });
  return { stop, result };
}
