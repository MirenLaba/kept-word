# Example: deleting files

Gates before anything is deleted. Shows three things:

1. **Patterns in `applies_to`** - `delete-*` covers `delete-files`, `delete-records`, and so on.
2. **A custom python check** - `checks/protected_paths.py` decides whether the target is safe.
3. **Overrides** - `allow_override` is `true`, so a person can pass a failed stop once:

   ```bash
   kept-word before delete-files --param path=tmp/cache --override "<YOUR_REASON>"
   ```

   The override is not silent: it goes to the review queue (`kept-word blocks list`)
   and stays there until someone describes how the rules were improved
   (`kept-word blocks close B-0001 --how "..."`).

Replace `<YOUR_...>` placeholders, then:

```bash
kept-word validate
kept-word before delete-files --param path=<YOUR_TARGET>
```

With the Claude Code hook installed, any Bash command matching `rm`, `del`,
`Remove-Item` or `rmdir` runs this gate first; the command text is passed to the
python check as `params["subject"]`.
