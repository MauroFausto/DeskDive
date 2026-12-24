# DeskDive — agent instructions

## Idioma (pt-BR)

Neste repositório e workspace: comunicação com o operador, mensagens de commit, comentários de código novos ou alterados e textos de saída em **português do Brasil**, salvo citação literal de erros, APIs ou nomes oficiais em inglês.

## HARD RULE — `deskdive` on PATH = repo-built binary (not GitHub download)

When working in this repository (local dev, HITL, MCP, daemon):

1. **Never** run or assume `~/.local/bin/deskdive` (or any install script output) unless it is **the same file** as the repo binary you just built (`target/release/deskdive` for shipped parity, or `target/release-local/deskdive` for fast local HITL) — same inode after `realpath`, or matching SHA-256.
2. **Fast local iteration (typical ~30–90s rebuild):**
   ```sh
   cargo build --profile release-local --features wayland
   PROFILE=release-local ./scripts/link-repo-release-bin.sh
   ```
   `release-local` turns off fat LTO and uses parallel codegen; binary is larger and not identical to GitHub releases.
3. **Shipped release parity** (CI / tags use `--release` only):
   ```sh
   cargo build --release --features wayland
   ./scripts/link-repo-release-bin.sh
   ```
   That symlinks `~/.local/bin/deskdive` → `target/release/deskdive` (`lto = fat`, `codegen-units = 1`, `opt-level = s`).
4. MCP, `deskdive connect`, and Cursor must resolve **`DESKDIVE_BIN`** or `current_exe()` to a repo build — not an older GitHub download.
5. If the user asks to run the app for HITL: **build (if needed) → link → verify hash → then** start daemon/UI. Prefer `release-local` unless they need exact release binary behavior/size.

Optional verify:

```sh
sha256sum target/release/deskdive ~/.local/bin/deskdive
```