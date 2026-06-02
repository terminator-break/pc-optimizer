# Game Booster & PC Optimizer

A simple desktop application to speed up Windows for gaming, monitor system performance, clean up junk files, and manage startup programs. Built with Python and tkinter.

![Monitoring](screenshots/monitoring.png)
![Game Mode](screenshots/boost.png)

## Key Features

- **Real-time system monitoring** — CPU, RAM, GPU load, temperatures, and disk usage.
- **Game Mode**:
  - Boost game process priority
  - Switch to the "High Performance" power plan
  - Stop unnecessary background services
  - Clear memory cache
- **System cleanup** — temporary Windows files, browser cache, Recycle Bin, Prefetch, and more.
- **Startup manager** — view and remove programs that launch with Windows (from Registry and the Startup folder).
- **Optimization tips** — recommendations for drivers, in-game settings, and general system tweaks.

## Requirements

- Windows 10 / Windows 11 (tested on these versions)
- Python **3.8 or newer**
- **Administrator rights** for most boost and cleanup features (the app warns you if launched without them)

## Installation & First Launch

### 1. Download the project

Clone the repository or download the ZIP archive:

```bash
git clone https://github.com/yourusername/pc-optimizer.git
cd pc-optimizer