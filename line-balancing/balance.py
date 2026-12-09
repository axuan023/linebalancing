
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds


def balance_line(tasks, num_stations):
    task_ids = list(tasks.keys())
    n_tasks = len(task_ids)
    n_vars = n_tasks * num_stations + 1   # all the x's, then c at the end
    c_index = n_vars - 1

    def x_index(task_pos, station):
        return task_pos * num_stations + station

    rows = []
    lower = []
    upper = []

    # 1. every task goes to exactly one station
    for i in range(n_tasks):
        row = np.zeros(n_vars)
        for s in range(num_stations):
            row[x_index(i, s)] = 1
        rows.append(row)
        lower.append(1)
        upper.append(1)

    # 2. every station's total time <= c
    for s in range(num_stations):
        row = np.zeros(n_vars)
        for i, t in enumerate(task_ids):
            row[x_index(i, s)] = tasks[t]["time"]
        row[c_index] = -1
        rows.append(row)
        lower.append(-np.inf)
        upper.append(0)

    # 3. order: station number of "before" task <= station number of task
    position = {t: i for i, t in enumerate(task_ids)}
    for t in task_ids:
        for before in tasks[t]["after"]:
            row = np.zeros(n_vars)
            for s in range(num_stations):
                row[x_index(position[before], s)] += s
                row[x_index(position[t], s)] -= s
            rows.append(row)
            lower.append(-np.inf)
            upper.append(0)

    # objective: minimize c
    cost = np.zeros(n_vars)
    cost[c_index] = 1

    # x's are 0/1 integers, c is a normal number
    integrality = np.ones(n_vars)
    integrality[c_index] = 0
    low_bounds = np.zeros(n_vars)
    high_bounds = np.ones(n_vars)
    high_bounds[c_index] = np.inf

    result = milp(
        c=cost,
        constraints=LinearConstraint(np.array(rows), lower, upper),
        integrality=integrality,
        bounds=Bounds(low_bounds, high_bounds),
    )
    if not result.success:
        raise RuntimeError("the solver could not find a balanced line: " + result.message)

    # read the answer back into a list of stations
    line = [[] for _ in range(num_stations)]
    for i, t in enumerate(task_ids):
        for s in range(num_stations):
            if result.x[x_index(i, s)] > 0.5:
                line[s].append(t)
    return line, round(result.x[c_index])


def largest_candidate_rule(tasks, num_stations):
    # the classic by-hand method from industrial engineering courses:
    # fill one station at a time, always adding the LONGEST task whose
    # earlier tasks are done and that still fits under the cycle time.
    # try cycle times from the lowest possible upward until it fits.
    total = sum(t["time"] for t in tasks.values())
    longest = max(t["time"] for t in tasks.values())
    cycle = max(longest, -(-total // num_stations))   # rounded up

    while True:
        left = set(tasks)
        done = set()
        line = []
        while left:
            station = []
            load = 0
            while True:
                ready = [t for t in left
                         if all(b in done for b in tasks[t]["after"])
                         and load + tasks[t]["time"] <= cycle]
                if not ready:
                    break
                pick = max(ready, key=lambda t: (tasks[t]["time"], -t))
                station.append(pick)
                load += tasks[pick]["time"]
                left.remove(pick)
                done.add(pick)
            line.append(station)
            if len(line) > num_stations:
                break
        if not left and len(line) <= num_stations:
            while len(line) < num_stations:
                line.append([])
            return line, cycle
        cycle += 1
