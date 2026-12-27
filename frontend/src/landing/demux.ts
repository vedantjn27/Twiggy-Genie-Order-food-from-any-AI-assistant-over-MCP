import {
  createFile,
  MultiBufferStream,
  VisualSampleEntry,
  type Sample,
  type Track,
} from "mp4box";

export function demuxVideo(input: ArrayBuffer) {
  const file = createFile();
  const samples: Sample[] = [];
  let track: Track | undefined;
  let parseError = false;
  file.onError = () => {
    parseError = true;
  };
  file.onReady = (info) => {
    track = info.videoTracks[0];
    if (!track) return;
    file.setExtractionOptions(track.id, null, { nbSamples: 1000 });
    file.start();
  };
  file.onSamples = (_id, _user, batch) => samples.push(...batch);
  file.appendBuffer(Object.assign(input, { fileStart: 0 }));
  file.flush();
  if (parseError || !track || !samples.length) throw new Error("Invalid video");
  const selected = track as Track;
  const entry = file.getTrackById(selected.id)?.mdia.minf.stbl.stsd.entries[0];
  const box = entry instanceof VisualSampleEntry ? entry.avcC : undefined;
  if (!box || !selected.video) throw new Error("Unsupported video");
  const stream = new MultiBufferStream();
  box.write(stream);
  const config: VideoDecoderConfig = {
    codec: selected.codec,
    codedWidth: selected.video.width,
    codedHeight: selected.video.height,
    description: new Uint8Array(stream.buffer, 8),
  };
  return {
    samples,
    config,
    width: selected.video.width,
    height: selected.video.height,
  };
}
