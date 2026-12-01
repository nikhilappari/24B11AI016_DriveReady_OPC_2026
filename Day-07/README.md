# Day 7 owner approval with LangGraph in VS Code

This preparation exercise moves AutoMate AI development from Colab to VS Code.
Open the repository folder in VS Code and select the Python interpreter at
`.venv\Scripts\python.exe` using **Python: Select Interpreter**.

From the repository root, the initial PowerShell setup is

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Day-07\requirements.txt
```

To configure Groq locally, put your key in `Day-07/.env` under the name
`GROQ_API_KEY`. Git ignores this file. Run the verification from the repository root.

```powershell
.\.venv\Scripts\python.exe Day-07\check_setup.py
```

Check that the printed Python path is inside the project's `.venv` and that
`Package imports worked!` appears. The final line reports whether a key is present.
The check runs locally and makes zero API requests. Run the same command again
after reopening the terminal to verify the environment is reusable.


## Daily practical: owner approval

Run `.\.venv\Scripts\python.exe Day-07\task.py` from the repository root.
Try `Ravi, plum cake, 3, 2026-12-01`. Sales calculates INR 1500. The graph
pauses with an in-memory checkpoint and resumes the same thread after the owner
answers. Only an explicit yes writes the order to `data/orders.csv`. Try no,
then a malformed order, and check that neither adds a row. Enter quit to exit.
This fixed-format classroom exercise runs offline.
