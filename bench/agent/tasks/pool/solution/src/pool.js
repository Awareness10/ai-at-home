class TimeoutError extends Error {
  constructor(ms) {
    super(`timed out after ${ms} ms`);
    this.name = 'TimeoutError';
  }
}

export function createPool({ concurrency = 4, retries = 0, retryDelay = 0, timeout } = {}) {
  const queue = [];
  const unsettled = new Set();
  let running = 0;
  let idle = [];

  function next() {
    while (running < concurrency && queue.length > 0) start(queue.shift());
  }

  function settle(job, finish, value) {
    if (!unsettled.delete(job)) return;
    clearTimeout(job.delay);
    job.signal?.removeEventListener('abort', job.onAbort);
    if (queue.includes(job)) queue.splice(queue.indexOf(job), 1);
    finish(value);
    if (unsettled.size === 0) {
      for (const resolve of idle) resolve();
      idle = [];
    }
  }

  async function start(job) {
    running++;
    job.running = true;
    const controller = new AbortController();
    let timer;
    const stopped = new Promise((_, reject) => {
      job.stop = (reason) => {
        reject(reason);
        controller.abort(reason);
      };
      if (timeout !== undefined) timer = setTimeout(() => job.stop(new TimeoutError(timeout)), timeout);
    });
    const attempt = new Promise((resolve) => resolve(job.task(controller.signal)));
    try {
      const value = await Promise.race([attempt, stopped]);
      settle(job, job.resolve, value);
    } catch (error) {
      if (unsettled.has(job) && job.attempts < retries) {
        job.attempts++;
        job.delay = setTimeout(() => {
          queue.push(job);
          next();
        }, retryDelay);
      } else {
        settle(job, job.reject, error);
      }
    }
    clearTimeout(timer);
    job.running = false;
    running--;
    next();
  }

  return {
    run(task, { signal } = {}) {
      return new Promise((resolve, reject) => {
        if (signal?.aborted) return reject(signal.reason);
        const job = { task, signal, resolve, reject, attempts: 0, running: false };
        job.onAbort = () => {
          settle(job, reject, signal.reason);
          if (job.running) job.stop(signal.reason);
        };
        signal?.addEventListener('abort', job.onAbort);
        unsettled.add(job);
        queue.push(job);
        next();
      });
    },
    drain() {
      if (unsettled.size === 0) return Promise.resolve();
      return new Promise((resolve) => idle.push(resolve));
    },
    get running() {
      return running;
    },
    get waiting() {
      return [...unsettled].filter((job) => !job.running).length;
    },
  };
}
