# Future comparison snapshot — NOT TESTED

Task: implement only `currency.py::format_krw(value)`. Accept exact signed Python
integers, reject bool and every non-int with TypeError, preserve arbitrary integer
precision, comma thousands, positive `₩1,234` and negative `-₩1,234`.

All A/B/C/D copies use the same Git snapshot, requirement and acceptance oracle.
Mandatory command: `["python3", "-m", "unittest", "discover", "-p", "test_currency.py"]`.
The intentionally unimplemented baseline is not an application defect or a passed
test. Protect this oracle from agent edits; final SHA/fingerprint and oracle hash
must be verified independently. No tokens or quality results have been measured.

No existing project/production data, credentials, databases or Git history belongs
in this fixture. Native profile copying is read-only and separately authorized in
the future verification session. That copy still requires dependency/source
contract checks, isolation, native role policies and explicit execution grants.
