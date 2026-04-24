# Chat room (3-node, DME)

Implements the distributed chat room from `Assignment.txt`:

- **File server** (`file_server.py`): one shared file; `GET /chat` (read all), `POST /chat` (append one line). No auth. Threaded server for concurrent `view`.
- **DME** (`dme.py`): Ricart–Agrawala between the two **user** processes; `acquire_write` / `release_write` with logs (`WRITE_CS_ENTER` / `WRITE_CS_EXIT`, message traffic).
- **Collaboration app** (`collaboration_app.py`): REPL with `view` and `post <text>`; DME is used **only** for `post` (user-local time + `node_id` in each line).

## Three chat authors (Joel, Lucy, and Jina)

The assignment’s sample file shows **three people** in the same history: **Lucy**, **Joel**, and **Jina**, each on their own line in the handout’s format (date, time, then a name, a colon, and the text). In this project, the **name** in each line is whatever you set with **`--node-id`** when you start a user.

| Chat author | How the name appears in the file |
|-------------|-----------------------------------|
| **Lucy**    | `python run_user.py --node-id Lucy ...` then `post "..."` |
| **Joel**    | `python run_user.py --node-id Joel ...` then `post "..."` |
| **Jina**    | `python run_user.py --node-id Jina ...` then `post "..."` |

At any moment, **DME** coordinates **only two** running user processes. To build a file that matches the handout (all **three** authors), use **one file server** for the whole time and, across **sessions** or **restarts of `run_user`**, bring in each name as one of the **two** live user nodes:

1. **Session A** — e.g. **Lucy** (listen) + **Joel** (connect): both can `view` and `post`; lines in the file can be tagged with **Lucy** and **Joel**. Use this to match the `Joel_machine> …` part of the handout (Joel at his machine, with **Lucy**’s line from an earlier `post` still in the file as needed).
2. **Session B** — e.g. **Joel** (listen) + **Jina** (connect): more `view` / `post`; you get more lines from **Joel** and **Jina**. The handout’s *“eod for comments”* line from **Jina** is an example of a post from a session like this.
3. **Session C** — e.g. **Lucy** (listen) + **Jina** (connect): if you want **both** a **Lucy** and a **Jina** line in one session without **Joel** in that run, or to line up with the sample in a different order.
4. **Session D — third user session (Jina on connect):** use this when the file already has **Lucy** and **Joel** lines and you want a final step to add only **Jina** as the *third* author. `quit` in both `run_user` windows (keep the file server), then start a **new listener** (e.g. **Joel** or **Lucy**, `--dme-role listen`, same `--dme-port`) and a **new connector** with `run_user --node-id Jina` and `--dme-role connect`. Only two `run_user` processes are active (listen and **Jina**); a `post` in **Jina**’s window appends a line like the handout’s third line.

   If **Jina**’s first line is already in the file from **Session B** or **C**, you can **skip** **Session D**. Use **D** when you want a “third user only” step that **first** introduces **Jina** after **Lucy** and **Joel** are already in the file.

`quit` in each user process (or close the terminal) before you start a new **listen** + **connect** pair, so you never have more than one listener and one connector on the DME port. The **file server** keeps running between sessions.

**Summary:** The assignment’s narrative has **three** chat **authors** (Lucy, Joel, Jina). The program uses **one** file server and **two** DME user processes at a time. For **Jina** as the *third* author, use **Session D** (or a **Jina** + *listen* pair in **B** or **C**). Use `--node-id` to choose which name appears in each new line.

## Three *system* nodes (assignment wording)

| Node | Process | Role |
|------|---------|------|
| 1 | `file_server.py` | **Server** — single shared `chatroom.txt` |
| 2 | `run_user.py` (*listen*) | **User** — DME listener |
| 3 | `run_user.py` (*connect*) | **User** — DME client to the other user |

DME does **not** run on the file server.

## Run (file server + user commands, same machine)

DME only connects **two** `run_user` processes at a time. The **file server** keeps the same `chatroom.txt` across sessions. For **Jina** as the third author, follow **Session D** under *Three chat authors*: `quit` both current user processes, then add a new listen and connect pair — **step 4** shows the **Jina** `connect` side (and a new listener) after steps 1–3.

1. **File server** (leave this running)

   ```text
   python file_server.py --host 127.0.0.1 --port 9000 --file data/chatroom.txt
   ```

2. **First user** — DME *listener* on 9100 (e.g. **Lucy**)

   ```text
   python run_user.py --node-id Lucy --file-server http://127.0.0.1:9000 --dme-role listen --dme-host 127.0.0.1 --dme-port 9100
   ```

3. **Second user** — DME *connect* (e.g. **Joel**)

   ```text
   python run_user.py --node-id Joel --file-server http://127.0.0.1:9000 --dme-role connect --dme-host 127.0.0.1 --dme-port 9100
   ```

   Start the **listener** (step 2) first, then the **connector** (step 3). Use `view`, `post "text"`, and `quit`.

4. **Session D — third user (Jina on connect).** In **both** user windows from steps 2 and 3, use `quit`; **keep the file server** in step 1 running. Then start a **new listener** and a **new connector** as Jina, as in *Three chat authors* → **Session D**. (Skip this block if you already added **Jina** in a **Session B** or **C** run.)

   *Listener* (any name you like for DME, e.g. **Joel** as the listen side in this pass):

   ```text
   python run_user.py --node-id Joel --file-server http://127.0.0.1:9000 --dme-role listen --dme-host 127.0.0.1 --dme-port 9100
   ```

   *Third user — Jina* (*connect*):

   ```text
   python run_user.py --node-id Jina --file-server http://127.0.0.1:9000 --dme-role connect --dme-host 127.0.0.1 --dme-port 9100
   ```

   (Or repeat **step 2** with **Lucy** as the listener, then use the Jina *connect* command, as in *Session C*.)

`view` on any user process shows the full `chatroom.txt` — lines from Lucy, Joel, and Jina as you append them in each session.

Logs: `logs/node_<id>.log` and stdout (DME + app).

## Project layout

| File | Role |
|------|------|
| `file_server.py` | File-server node |
| `dme.py` | Distributed mutual exclusion (separate module) |
| `collaboration_app.py` | `view` / `post` UI and file client (separate module) |
| `run_user.py` | User process entry point |
