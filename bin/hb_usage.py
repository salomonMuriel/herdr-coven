"""hb --help for a coordinator's session."""

USAGE = """A coordinator's session:

  hb board                                the project's tasks, goals (and those done in the last 14
                                          days), runs, their agents and the free slots
  hb add "<title>" [notes] [--repo R] [--after ID]... [--importance I] [--goal G]
                                          a new To do task; --after makes it wait on ID,
                                          --goal files it under goal G
  hb edit ID [--title T] [--notes N] [--importance I] [--repo R] [--goal G|none]
             [--review none|person] [--base main|stack]
                                          change only the fields given; --goal none takes the
                                          task out of its goal
  hb after ID DEP... | hb after ID --none what the task waits on, replacing what it waited on
  hb move ID todo|doing|review [--yes]    move a task to a column (Done is hb complete); back to
                                          To do with open sessions needs --yes
  hb restore ID                           bring back a deleted task with its dependencies
  hb file ID GOAL                         file a task under a goal ("none" takes it out)
  hb start ID... [--on MACHINE] [--auto] [--model MODEL]
                                          start agents on To do tasks as slots free up; they
                                          plan first and wait for you, unless --auto. --model
                                          starts them on that model, for those sessions only
  hb stop-run RUNID                       a run starts no more tasks; started ones go on
  hb tell ID "<message>"                  send a task's agent a message
  hb accept ID                            the person accepted the task in Review: its agent
                                          merges and pushes, then it moves to Done
  hb complete ID... ["<note>"] [--yes]    move tasks to Done, the note (any last argument that
                                          isn't a bare id) as their report; a working or blocked
                                          agent needs --yes, which stops it
  hb delete ID... [--yes]                 delete tasks; open sessions need --yes, which stops their
                                          agents and closes them first
  hb goal "<title>" [notes]               a new goal for the project (after the person agrees)
  hb goal edit ID [--title T] [--notes N] change a goal's title or notes
  hb goal done ID | hb goal reopen ID     mark a goal done, or active again
  hb goal delete ID                       delete a goal; its tasks stay, under no goal
  hb repo add NAME | hb repo remove NAME  the project's repos: NAME is a folder in ~/git (or
                                          group/repo); remove refuses a repo with open tasks
  hb review none|person                   the project's review default
  hb ask [ID]... "<question>"             pass a question on to the person, then wait; name the
                                          tasks it is about, and the board stops reminding you
                                          of them
  hb note "<text>"                        what you're doing, for your row
  hb rotate                               end this shift: once now.md was committed in the last
                                          10 minutes, the window clears this session and sends
                                          the brief again in the same terminal
  hb show                                 which project you coordinate

Only when the person asks for it in your chat: hb complete, hb delete, hb goal delete,
hb review and hb edit --review. Everything else is part of your work."""
