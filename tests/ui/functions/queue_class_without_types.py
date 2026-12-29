import heapq


class Job:
    def __init__(self, name: str, at: int):
        self.name = name
        self.at = at


class Queue:
    def __init__(self):
        self.heap = []
        self.jobs = {}
        self.history = []

    def push(self, job):
        self.jobs[job.name] = job
        heapq.heappush(self.heap, (job.at, job.name))

    def run(self):
        while self.heap:
            at, name = heapq.heappop(self.heap)
            job = self.jobs.pop(name)
            self.history.append((at, job.name, "done"))
        return self.history


def main():
    q = Queue()
    q.push(Job("b", 5))
    q.push(Job("a", 2))
    print(q.run())


if __name__ == "__main__":
    main()
