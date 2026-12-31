# Key pair login for the dbt service user

**Used for the live Snowflake build on 2026-12-31.** Private keys stay outside the repository.

The service user `TF_DBT_SVC` has no password. dbt and `scripts/load_snowflake.py` sign in with a private key.
Snowflake holds only the matching public key.

## 1. Create the key pair

Keep both files outside the repository, in your user folder. `openssl` ships with Git for Windows; run these in Git Bash.
Each command asks for the passphrase.

```bash
mkdir -p ~/.snowflake
openssl genrsa 2048 | openssl pkcs8 -topk8 -v2 aes-256-cbc -inform PEM -out ~/.snowflake/tf_dbt_svc.p8
openssl rsa -in ~/.snowflake/tf_dbt_svc.p8 -pubout -out ~/.snowflake/tf_dbt_svc.pub
```

`.gitignore` also excludes `*.p8` and `*.pem`, as a second guard only.

## 2. Register the public key

After `sql_snowflake/00_bootstrap.sql`, run this in Snowsight. Paste the body of `tf_dbt_svc.pub` without the
`BEGIN` and `END` lines. A public key is not secret, but it is not committed either.

```sql
use role useradmin;
alter user tf_dbt_svc set rsa_public_key = '<public key body>';
desc user tf_dbt_svc;  -- RSA_PUBLIC_KEY_FP is now filled
```

To rotate, set `rsa_public_key_2` to a new key, switch the local file, then unset the old one.

## 3. Set the environment variables

Set them in the shell that runs dbt. Do not write them to a file in the repository.

```powershell
$env:SNOWFLAKE_ACCOUNT = "<organization>-<account>"
$env:SNOWFLAKE_PRIVATE_KEY_PATH = "$env:USERPROFILE\.snowflake\tf_dbt_svc.p8"
$env:DBT_ENV_SECRET_SNOWFLAKE_PASSPHRASE = [System.Net.NetworkCredential]::new("", (Read-Host "Passphrase" -AsSecureString)).Password
```

`Read-Host` keeps the passphrase out of the shell history. The `DBT_ENV_SECRET_` prefix makes dbt hide the value in
its logs. Close the shell when done.

## 4. Python environment

```powershell
python -m venv $env:USERPROFILE\tfsf
```

```powershell
& $env:USERPROFILE\tfsf\Scripts\python -m pip install -r requirements-snowflake.txt
```

Use a short folder path as above. On Windows the Snowflake connector fails with
`ImportError: DLL load failed ... The filename or extension is too long` when the environment sits in a deep folder.

## 5. Check the login

```powershell
& $env:USERPROFILE\tfsf\Scripts\dbt debug --project-dir dbt --profiles-dir dbt --target snowflake
```
