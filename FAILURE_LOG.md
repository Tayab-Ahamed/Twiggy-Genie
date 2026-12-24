# Failure and fix

During the first commerce test run, three tests failed with `Dish not found` for D0001. The app created its tables, but the test database had no restaurant or dish rows. The route was behaving correctly; the fixture was incomplete.

I changed the shared test client fixture to run the id-preserving seed before yielding the client. The same route tests then passed with the supplied 120 restaurants and 3,000 dishes. I also replaced fixed conversation IDs in Genie tests with UUIDs after a repeat run hit a database uniqueness error. The full suite now passes repeatedly.

This is why a route test needs to control both schema and reference data, and why persistent local test databases need unique test identifiers.
