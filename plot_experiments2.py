#!/usr/bin/env python3

from matplotlib.gridspec import GridSpec
import matplotlib.pyplot as plt
import numpy as np
import os
import argparse
import yaml
from pydantic import BaseModel

class VersionInformation(BaseModel):
    ptpsim_version: str
    kernel_version: str
    ptp4l_version: str
    phc2sys_version: str

class ShutdownEvent(BaseModel):
    pass

class PhcPoll(BaseModel):
    phc_time: float

class PTP4LLog(BaseModel):
    path_delay: float
    offset_from_master: float
    frequency: float
    state: str

class RealTimeEvent(BaseModel):
    delay_sec: int
    delay_nsec: int

class Data(BaseModel):
    PhcPollingResult: 'PhcPoll | None' = None
    Ptp4lLog: 'PTP4LLog | None' = None
    RealDelay: 'RealTimeEvent | None' = None
    Shutdown: 'ShutdownEvent | None' = None
    VersionInfo: 'VersionInformation | None' = None

class Event(BaseModel):
    message_type: str
    node: str
    relative_timestamp: float
    data: Data

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plot experiment results")
    parser.add_argument("--grandmaster", type=str, required=False, help="Name of the node that is the grandmaser clock", default="node1")
    parser.add_argument("--selected-node", type=str, required=False, help="Name of the node to plot PHC polling results for", default="node2")
    parser.add_argument("--results-dir", type=str, required=True, help="Directory containing experiment results")
    parser.add_argument("--output-file", type=str, default="experiment_results.png", help="Output file for the plot")

    return parser.parse_args()

def load_events(results_dir: str) -> list[Event]:
    """
    Return a list of loaded Events, for plotting.
    """
    # Read the events.yaml, which contains a list of event objects
    events_file = os.path.join(results_dir, "events.yaml")
    with open(events_file, "r") as f:
        events = [ Event(**event_dict) for event_dict in yaml.safe_load_all(f) if event_dict is not None ]
    return events

def main():
    args = parse_args()
    events = load_events(args.results_dir)

    # Get min and max timestamp
    min_timestamp = min(event.relative_timestamp for event in events)
    max_timestamp = max(event.relative_timestamp for event in events)

    slave_node_events = [ event for event in events if event.node == args.selected_node ]
    grandmaster_node_events = [ event for event in events if event.node == args.grandmaster ]

    slavePtp4lLogEvents = [ event for event in slave_node_events if event.data.Ptp4lLog is not None ]

    slavePhcPollEvents = [ event for event in slave_node_events if event.data.PhcPollingResult is not None ]
    masterPhcPollEvents = [ event for event in grandmaster_node_events if event.data.PhcPollingResult is not None ]

    slaveRealTimeEvents = [ event for event in slave_node_events if event.data.RealDelay is not None ]
    masterRealTimeEvents = [ event for event in grandmaster_node_events if event.data.RealDelay is not None ]

    # Create multiple subplots in one figure
    # Figure 1: Plot path delay with respect to time
    # Also plot the frequency as a red line on the same plot, with a secondary y-axis
    path_delays = [ (event.relative_timestamp, event.data.Ptp4lLog.path_delay / 1e6) for event in slavePtp4lLogEvents ]
    frequency_offset = [ (event.relative_timestamp, event.data.Ptp4lLog.frequency / 1e3) for event in slavePtp4lLogEvents ]
    states = [ (event.relative_timestamp, event.data.Ptp4lLog.state) for event in slavePtp4lLogEvents ]
    delay_adjustments = [ (event.relative_timestamp, event.data.RealDelay.delay_sec * 1e3 + event.data.RealDelay.delay_nsec / 1e6) for event in slaveRealTimeEvents ]

    fig = plt.figure(figsize=(10, 14))
    gs = GridSpec(5, 1, figure=fig, height_ratios=[3, 3, 3, 1, 3])

    ax1 = fig.add_subplot(gs[0, 0])

    timePoints = [t for t, _ in delay_adjustments]
    dataPoints = [d for _, d in delay_adjustments]

    timePoints.append(max_timestamp)
    dataPoints.append(dataPoints[-1])  # Extend the last value to the end of the time range

    ax1.plot(timePoints, dataPoints, label="Delay Adjustments", drawstyle="steps-post")
    ax1.set_xlabel("Time (s)")
    ax1.set_xlim(min_timestamp, max_timestamp)
    ax1.set_ylabel("Delay Adjustment (ms)")
    ax1.set_title("Introduced Delay")
    ax1.legend()
    ax1.grid()

    ax2 = fig.add_subplot(gs[1, 0], sharex=ax1)
    ax2.plot([t for t, _ in path_delays], [d for _, d in path_delays], label="Path Delay", drawstyle="steps-post")
    ax2.set_xlabel("Time (s)")
    ax2.set_xlim(min_timestamp, max_timestamp)
    ax2.set_ylabel("Path Delay (ms)")
    # Plot frequency on the same plot with a secondary y-axis
    ax3 = ax2.twinx()
    ax3.plot([t for t, _ in frequency_offset], [f for _, f in frequency_offset], label="Frequency Offset", color="red", drawstyle="steps-post")
    ax3.set_ylabel("Frequency Offset (ppm)", color="red")
    ax3.set_xlim(min_timestamp, max_timestamp)
    ax3.tick_params(axis='y', labelcolor="red")

    ax2.set_title("PTP4L: Measured Path Delay and Applied Frequency Offset")
    ax2.legend()
    ax2.grid()

    # Figure 3: Delta between slave PHC relative to master PHC, with respect to time
    # Get the PHC polling results for master and slave

    # The relative timestamps are slightly offset, so we need to interpolate the PHC polling results to get the delta between slave and master at the same timestamps
    master_phc_times = [ event.data.PhcPollingResult.phc_time * 1e3 for event in masterPhcPollEvents ]
    slave_times = [ event.relative_timestamp for event in slavePhcPollEvents ]
    slave_phc_times = [ event.data.PhcPollingResult.phc_time * 1e3 for event in slavePhcPollEvents ]

    # Interpolate master PHC times at slave timestamps
    #master_phc_times_interp = np.interp(slave_times, master_times, master_phc_times)
    master_phc_times_interp = master_phc_times
    phc_deltas = [ slave_phc- master_phc for slave_phc, master_phc in zip(slave_phc_times, master_phc_times_interp) ]

    ax6 = fig.add_subplot(gs[2, 0], sharex=ax1)
    ax6.plot(slave_times, phc_deltas, label="Offset from Master", drawstyle="steps-post")
    ax6.set_xlabel("Time (s)")
    ax6.set_xlim(min_timestamp, max_timestamp)
    ax6.set_ylabel("PHC Delta (ms)")
    ax6.set_title("Real Offset From Master")
    ax6.legend()
    ax6.grid()

    # Add a figure to indicate the state of ptp4l
    # "s0" is dark grey, "s1" is light grey, and "s2" is green
    state_colors = {"s0": "darkgrey", "s1": "lightgrey", "s2": "green"}
    ax4 = fig.add_subplot(gs[3, 0])
    ax4.set_ylim(0, 1)
    
    # Fill between current state and the next with the color corresponding to the state
    for i in range(len(states) - 1):
        t1, state1 = states[i]
        t2, state2 = states[i + 1]
        ax4.fill_betweenx([0, 1], t1, t2, color=state_colors.get(state1, "white"), alpha=1.0)

    ax4.set_xlabel("Time (s)")
    ax4.set_xlim(min_timestamp, max_timestamp)
    ax4.set_yticks([])
    ax4.set_title("PTP4L Servo State")
    # Set legend for the states
    handles = [ plt.Rectangle((0, 0), 1, 1, color=color) for color in state_colors.values() ]
    labels = [ f"State {state}" for state in state_colors.keys() ]
    ax4.legend(handles, labels, bbox_to_anchor=(1.05, 1), loc='upper left')
    ax4.grid(False)

    # Figure 2: Get offset from master with respect to time
    offsets = [ (event.relative_timestamp, event.data.Ptp4lLog.offset_from_master / 1e6) for event in slavePtp4lLogEvents ]

    ax5 = fig.add_subplot(gs[4, 0], sharex=ax1)
    ax5.plot([t for t, _ in offsets], [o for _, o in offsets], label="Offset from Master", drawstyle="steps-post")
    ax5.set_xlabel("Time (s)")
    ax5.set_xlim(min_timestamp, max_timestamp)
    ax5.set_ylabel("Offset (ms)")
    ax5.set_title("Offset from Master Measured By PTP4L")
    ax5.legend()
    ax5.grid()

    plt.tight_layout()
    plt.savefig(args.output_file)

if __name__ == "__main__":
    main()