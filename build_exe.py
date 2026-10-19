#!/usr/bin/env python3
"""
build_exe.py - package the agent as a standalone Windows executable.

    python build_exe.py     ->  dist/Huberman Lab Atlas.exe

The window title, taskbar entry and process name all read "Huberman Lab Atlas".
Only possible at a sane size because the embedding backend is fastembed (ONNX)
rather than PyTorch; excluding torch below keeps the build near ~110 MB instead
of ~700 MB. spaCy is excluded too - the gazetteer entity extraction is plain
regex, not spaCy NER, so it's not a runtime dependency.

Note for anyone distributing the result: an unsigned PyInstaller binary
downloaded from the internet trips SmartScreen and some antivirus heuristics.
That is expected for unsigned executables, not a sign of a problem - users who
prefer to avoid it can run run_agent.bat instead.
"""
import os, shutil, sys

NAME = "Huberman Lab Atlas"
HERE = os.path.dirname(os.path.abspath(__file__))

args = [
    "--name", NAME,
    "--onefile",
    "--console",
    "--clean",
    "--add-data", f"data{os.pathsep}data",
    "--add-data", f"static{os.pathsep}static",
    "--add-data", f"topics.json{os.pathsep}.",
    "--add-data", f"gazetteer.json{os.pathsep}.",
    "--collect-all", "fastembed",
    "--hidden-import", "ask_huberman",
    "--hidden-import", "build_graph",
    # Not needed at runtime; excluding them is what keeps the binary small.
    "--exclude-module", "torch",
    "--exclude-module", "sentence_transformers",
    "--exclude-module", "transformers",
    "--exclude-module", "matplotlib",
    "--exclude-module", "scipy",
    "--exclude-module", "spacy",
    "--exclude-module", "tkinter",
    "huberman_agent.py",
]

if __name__ == "__main__":
    print(f"building {NAME}.exe ...\n")
    import PyInstaller.__main__ as pyi
    os.chdir(HERE)
    for stale in ("build", "dist"):
        shutil.rmtree(stale, ignore_errors=True)
    try:
        pyi.run(args)
        r = type("R", (), {"returncode": 0})
    except SystemExit as e:
        r = type("R", (), {"returncode": e.code or 1})
    exe = os.path.join(HERE, "dist", f"{NAME}.exe")
    if r.returncode == 0 and os.path.exists(exe):
        mb = os.path.getsize(exe) / 1048576
        print(f"\nbuilt: {exe}  ({mb:.0f} MB)")
        for junk in ("build", f"{NAME}.spec"):
            p = os.path.join(HERE, junk)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else (
                os.remove(p) if os.path.exists(p) else None)
    else:
        sys.exit("build failed")
