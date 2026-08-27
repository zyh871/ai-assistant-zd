# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is an automated answer helper application (自动化答题助手) that:
- Loads question banks from various document formats (docx, pdf, txt, md, json)
- Matches questions from clipboard using fuzzy matching
- Automatically outputs answers with simulated typing (configurable speed, optional random pauses)
- Supports global hotkey trigger (default F8) and system tray operation

**Platform**: Windows only - uses Windows ctypes for keyboard input simulation and requires admin privileges for global hotkey registration.

## Commands

### Run the application
```bash
python main.py
```

Or with pythonw for background execution:
```bash
pythonw main.py
```

### Install dependencies
```bash
pip install -r requirements.txt
```

## Architecture

The application follows a simple layered architecture:

```
main.py (entry point)
    └── AnswerGUI (gui.py) - Tkinter GUI + system tray
            └── AutoAnswerCore (core.py) - Business logic coordinator
                    ├── DocumentParserManager (document_parser.py) - Multi-format file parsing
                    ├── InputHandlerManager (input_handler.py) - Global hotkey via keyboard library
                    └── unicode_input.py - Windows ctypes keyboard simulation
```

### Key Components

**core.py**: Central coordinator. Manages question/answer data, typing settings, and orchestrates the answer output flow. Main method `output_answer_from_clipboard()` reads clipboard, fuzzy-matches against loaded questions, and spawns a typing thread.

**document_parser.py**: Strategy pattern with `DocumentParser` abstract base class. Three parsers (DocxParser, TextParser, JsonParser) each implement different recognition strategies. DocxParser uses multiple heuristics: heading styles, bold text, and numbered patterns. DocumentParserManager selects appropriate parser by file extension.

**input_handler.py**: Global hotkey registration using `keyboard` library. Supports multiple callbacks per hotkey.

**unicode_input.py**: Low-level Windows keyboard simulation using ctypes SendInput API. Handles Unicode characters and Enter key. Key feature: `auto_enter` option triggers Enter after `:` and `;` characters for code formatting.

**gui.py**: Tkinter GUI with system tray (pystray). Key design: closing window hides to tray instead of exiting; actual exit via tray menu "退出" option.

**config.py**: JSON-based configuration with dot-notation access (e.g., `config.get("typing.speed")`). Config persisted to `config.json`.

**utils.py**: Fuzzy matching using `difflib.get_close_matches()` with configurable cutoff threshold (default 0.6).

## Configuration

`config.json` structure:
```json
{
    "input": { "hotkey": "f8" },
    "typing": { "speed": 0.5, "random_pause": false },
    "ai": { ... }  // ModelScope 云端 API 配置（api_key/model/timeout/max_retries/retry_delay）
}
```

## Important Notes

- Admin privileges required for global hotkey registration
- Question bank JSON format expects `question` and `answer` fields (or `问题`/`答案` in Chinese)
- Typing is threaded to avoid blocking GUI
- The auto_enter feature in unicode_input.py triggers Enter after `:` and `;` for code formatting