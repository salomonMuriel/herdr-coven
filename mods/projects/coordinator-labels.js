// Names a coordinator shares with bin/hb_coordinator.py, bin/herdr-ask and the hub.
export const COORDINATOR_TITLE = "Coordinator";
export const coordinatorTabName = (project) => `\u25c6 ${project?.name ?? COORDINATOR_TITLE}`;
// On the coordinator's terminal: its project. On a worker's: the project whose coordinator handles it.
export const COORDINATOR_LABEL = "herdr.coordinator";
export const COORDINATED_LABEL = "herdr.coordinated";
// hb tell and hb accept start every message to a worker with this.
export const COORDINATOR_PREFIX = "[coordinator]";
// hb ask sets both; the person's next prompt in that terminal clears them.
export const ASK_LABEL = "herdr.coordinator.ask";
export const ASKED_LABEL = "herdr.coordinator.asked";
// Every message the board sends a coordinator starts with this, so herdr-ask tells it from the person's.
export const BOARD_PREFIX = "[board]";
// On the coordinator's terminal: JSON {taskId: {acted, told}}, the last time (epoch ms) its hb
// tell, hb accept or hb ask touched each task (acted), and its last tell or accept (told).
export const ACTED_LABEL = "herdr.coordinator.acted";
// On the coordinator's terminal: when the window's watch last ran (epoch ms), for the hub.
export const WATCH_AT_LABEL = "herdr.watch.at";
// On a worker's terminal: when the window last nudged it for stopping without a report.
export const NUDGED_LABEL = "herdr.nudged.at";
// On the coordinator's terminal: the web page leaves each answer as <prefix><epoch ns>=<line>; the
// watch queues it with the other board messages and removes the label.
export const WEB_ANSWER_PREFIX = "herdr.board.web.";
// On the coordinator's terminal: hb rotate asks the window to clear the session and brief it
// again, "<epoch ms>:<Claude Code session id>"; the window removes it once both went in.
export const ROTATE_LABEL = "herdr.rotate";
// On the coordinator's terminal: when the window asked it to rotate at high context (epoch ms),
// once per episode; removed when its context reads below the threshold again.
export const ROTATE_ASKED_LABEL = "herdr.rotate.asked";
// On the coordinator's terminal: bin/herdr-ask stamps the person's last typed prompt (epoch ms).
export const PERSON_AT_LABEL = "herdr.person.at";
