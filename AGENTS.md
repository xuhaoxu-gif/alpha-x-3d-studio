# Alpha-X 3D Studio

For physical 3D design, printing preparation and follow-up edits, use the local
Alpha-X Studio tools when available. For source-code work, use normal development tools.

1. Call `studio_launch` to open or reuse Studio. When asked for the tea canister example (茶叶罐样例), pass `{"example":"tea-jar"}`. Use the returned local URL in the current Codex desktop conversation's right-hand browser. Reuse an existing matching tab without refreshing unsaved work. On a CLI without a browser, show the URL.
2. Wait for the panel to connect automatically. Respect an explicit disconnect. Use `studio_state` to read the active design and selection. With multiple panels, match the number displayed in the intended panel. If no matching panel is identifiable, ask before editing.
3. For questions, answer without editing. To change geometry, send `studio_apply` the latest revision, a concise intent in the user's language and one valid plan. Respect a locked part. Read back the model after each change and before retrying an uncertain operation.
4. View-only assembly poses and print coordinates are separate. Never claim that mesh bounds prove mechanical fit or sealing. Do not start a print.
