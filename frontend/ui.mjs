export function filterJobs(jobs, status) {
  return status ? jobs.filter(job => job.status === status) : jobs;
}

export function workerRows(workers) {
  return Object.entries(workers)
    .sort(([firstWorker, firstCount], [secondWorker, secondCount]) =>
      secondCount - firstCount || firstWorker.localeCompare(secondWorker));
}
