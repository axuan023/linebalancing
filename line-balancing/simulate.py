
import random


def simulate_line(line, tasks, shift_seconds=8 * 3600, buffer_size=2,
                  mtbf=3600, mttr=120, scrap_rate=0.01, seed=0):
    random.seed(seed)
    n = len(line)

    base_time = []
    for station_tasks in line:
        base_time.append(sum(tasks[t]["time"] for t in station_tasks))

    has_part = [False] * n    # station is holding a part
    work_left = [0.0] * n      # seconds of work left on that part
    done = [False] * n       # part is finished and waiting to move on
    down_left = [0] * n        
    # seconds of repair left
    buffers = [0] * (n - 1)    # buffers[s] sits between station s and s+1

    stats = []
    for s in range(n):
        stats.append({"working": 0, "starved": 0, "blocked": 0, "down": 0,
                      "made": 0, "scrapped": 0})
    good_parts = 0

    for second in range(shift_seconds):
        # go from the last station to the first, so parts move one step per second
        for s in reversed(range(n)):
            st = stats[s]

            # broken: wait for repair
            if down_left[s] > 0:
                down_left[s] -= 1
                st["down"] += 1
                continue

            # finished part: try to move it on
            if done[s]:
                if s == n - 1:
                    good_parts += 1
                    done[s] = False
                    has_part[s] = False
                elif buffers[s] < buffer_size:
                    buffers[s] += 1
                    done[s] = False
                    has_part[s] = False
                else:
                    st["blocked"] += 1
                    continue

            # no part: try to get one
            if not has_part[s]:
                if s == 0:
                    got_part = True
                elif buffers[s - 1] > 0:
                    buffers[s - 1] -= 1
                    got_part = True
                else:
                    got_part = False

                if not got_part:
                    st["starved"] += 1
                    continue
                has_part[s] = True
                work_left[s] = base_time[s] * random.uniform(0.9, 1.1)

            # work for one second
            st["working"] += 1
            work_left[s] -= 1

            # random breakdown while working
            if random.random() < 1 / mtbf:
                down_left[s] = max(1, round(random.expovariate(1 / mttr)))

            # part finished
            if work_left[s] <= 0:
                st["made"] += 1
                if random.random() < scrap_rate:
                    st["scrapped"] += 1
                    has_part[s] = False
                else:
                    done[s] = True

    return stats, good_parts, base_time


def oee(station_stats, ideal_time, shift_seconds):
    up_time = shift_seconds - station_stats["down"]
    made = station_stats["made"]
    availability = up_time / shift_seconds
    performance = min(1.0, ideal_time * made / up_time) if up_time > 0 else 0
    quality = (made - station_stats["scrapped"]) / made if made > 0 else 0
    return availability, performance, quality, availability * performance * quality
