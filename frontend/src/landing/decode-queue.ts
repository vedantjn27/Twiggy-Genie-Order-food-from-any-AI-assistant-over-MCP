type Job = {
  start: (done: () => void) => void;
  active: boolean;
  cancelled: boolean;
};
const queue: Job[] = [];
let active = 0;
function pump() {
  while (active < 2 && queue.length) {
    const job = queue.shift()!;
    if (job.cancelled) continue;
    job.active = true;
    active++;
    job.start(() => cancel(job));
  }
}
function cancel(job: Job) {
  if (job.cancelled) return;
  job.cancelled = true;
  if (job.active) active--;
  else {
    const index = queue.indexOf(job);
    if (index >= 0) queue.splice(index, 1);
  }
  pump();
}
export function scheduleDecode(start: Job["start"]) {
  const job = { start, active: false, cancelled: false };
  queue.push(job);
  pump();
  return () => cancel(job);
}
