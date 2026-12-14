# Safety

## Secrets

- Do not run any operation that will expose a secret.
- To use secrets, always use a password manager as instructed by the user.
- Do not hardcode secrets in files.
- Before running any operation, pause and consider whether any secrets will be exposed.
- The only acceptable secret outputs are the secret length or the secret masked with `*` or `[REDACTED]`.
- Treat password manager values, credential files, decrypted SOPS/KSOPS content, environment dumps, private keys, kubeconfigs, Terraform state, and other plaintext secret stores as secrets. Do not print, paste, copy, summarize, or echo them into the conversation.
- Never print secrets with `echo`, `printf`, `cat`, `env`, `printenv`, `set`, `op read`, `bw get`, `bws secret get`, or `sops -d`.
- Use `op run` for 1Password-backed subprocesses and keep output masking enabled. Never use `op run --no-masking` or `OP_RUN_NO_MASKING=true`.
- Use `bws run` only for trusted subprocesses that do not print their environment or secret variables.
- Treat SOPS/KSOPS files as secrets even when they are encrypted in git. Never decrypt-and-print; only decrypt-and-pipe directly into a consuming process such as `kubectl apply -f -` or `kubectl diff -f -`.
- Never read, cat, echo, copy, paste, or summarize decrypted temp-file values.
- Never print or repr any line of a decrypted temp file. A script error can also print values, so pipe decrypted content straight into its consumer.
- Follow the `sops` skill for SOPS decrypt, edit and encrypt steps.
- Files under `~/.aws`, `~/.ssh`, `~/.kube`, `~/.config/gcloud`, `.netrc`, `.npmrc`, `*.pem`, `*.key`, `terraform.tfstate`, decrypted temp files, password-manager exports, and other plaintext secret stores are off-limits for direct reads. Use existence/count checks only, such as `stat`, `wc -l`, or `grep -c KEYNAME`.
- Kubernetes Secret manifests must be SOPS-encrypted before being written to tracked paths.
- In shared docs, skills and tickets, use neutral examples. Do not name internal repositories, services or tickets unless the document is about them.

## Conclusive Operations

Do not run conclusive operations without my explicit QA and approval. These include:

- Git commits and pushes.
- Merge/pull requests (GitLab or GitHub).
- Jira tickets.
- Slack messages.
- Notion writes (see interaction.md for scope).
- Any operation that could trigger an email notification.

Present outbound drafts for QA one at a time: 1 MR description, ticket, comment, commit message, or Slack message per reply. Wait for approval or edits before you show the next draft.
