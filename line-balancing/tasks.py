

num_stations = 8


def load_tasks(path):
    tasks = {}
    section = None
    for line in open(path):
        line = line.strip()
        if line.startswith("<"):
            section = line
            continue
        if not line:
            continue
        if section == "<task times>":
            task, time = line.split()
            tasks[int(task)] = {"time": int(time), "after": []}
        elif section == "<precedence relations>":
            before, task = line.split(",")
            tasks[int(task)]["after"].append(int(before))
    return tasks


tasks = load_tasks("data/buxey.txt")


def station_time(station_tasks):
    total = 0
    for t in station_tasks:
        total += tasks[t]["time"]
    return total


def check_order(line):
    # make sure no task is done before a task it depends on
    station_of = {}
    for s, station_tasks in enumerate(line):
        for t in station_tasks:
            station_of[t] = s
    for t in tasks:
        for before in tasks[t]["after"]:
            if station_of[before] > station_of[t]:
                return False
    return True


def first_pass_line():
    # a typical first draft: take the tasks in their numbered order and give
    # each station about the same NUMBER of tasks (29 tasks / 8 stations),
    # without looking at how long each task takes.
    order = sorted(tasks)
    line = []
    start = 0
    for s in range(num_stations):
        end = round((s + 1) * len(order) / num_stations)
        line.append(order[start:end])
        start = end
    return line


current_line = first_pass_line()
