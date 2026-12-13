class TimeoutError extends Error {
  constructor(ms) {
    super(`timed out after ${ms} ms`);
    this.name = 'TimeoutError';
  }
}

export function createPool({ concurrency = 4, retries = 0, retryDelay = 0, timeout } = {}) {
  const queue = [];
  let running = 0;
  let delayed = 0;
  let idle = [];

  function next() {
    while (running < concurrency && queue.length > 0) {
      start(queue.shift());
    }
    if (running === 0 && queue.length === 0) {
      for (const resolve of idle) resolve();
      idle = [];
    }
  }

  async function start(job) {
    running++;
    const controller = new AbortController();
    const onAbort = () => controller.abort(job.signal.reason);
    job.signal?.addEventListener('abort', onAbort);

    let timer;
    const attempt = job.task(controller.signal);
    const limit = new Promise((_, reject) => {
      if (timeout === undefined) return;
      timer = setTimeout(() => {
        controller.abort();
        reject(new TimeoutError(timeout));
      }, timeout);
    });

    try {
      job.resolve(await Promise.race([attempt, limit]));
    } catch (error) {
      if (job.attempts < retries) {
        job.attempts++;
        delayed++;
        setTimeout(() => {
          delayed--;
          queue.push(job);
          next();
        }, retryDelay);
      } else {
        job.reject(error);
      }
    }
    clearTimeout(timer);
    running--;
    next();
  }

  return {
    run(task, { signal } = {}) {
      return new Promise((resolve, reject) => {
        queue.push({ task, signal, resolve, reject, attempts: 0 });
        next();
      });
    },
    drain() {
      if (running === 0 && queue.length === 0) return Promise.resolve();
      return new Promise((resolve) => idle.push(resolve));
    },
    get running() {
      return running;
    },
    get waiting() {
      return queue.length + delayed;
    },
  };
}
