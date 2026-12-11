# Contributing

1. Keep production mutations disabled in the default configuration.
2. Do not treat a directory, process, or HTTP liveness response as functional proof.
3. Add a regression test for every inventory, permission, ledger, or lifecycle change.
4. Keep host-specific reports, machine paths, credentials, and runtime state out of pull requests.
5. Run:

       PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
       python3 -m py_compile *.py

6. Describe the evidence level and limitations of each new capability.
