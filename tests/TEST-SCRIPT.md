TEST-SCRIPT.
## Develop
Ensure you have fully developed this test to be to the same level of quality, detail, where you confirm all functionality within the scope ( both positive and negative tests), to a forensic level, picking test cases that exercise against the use cases provided.

## Validate.
 Ensure it is to the full level of detail., quality, confirming all outputs format, structure, contents, langauge, file type as appropriate. Enure all output is clearly availabe for me to watch, log test activity and all outputs so they can be recovered/reviewed. Ensure you 100% check the test run for ZERO warningsna ZERO errors. Ensure tests use 100% API and src/ code and do not stub, hack, fallback any functionality - the test is to test 100% final functionality/performance/capability. Ensure you try all CRUD operations where appropriate. Your tests should exercise all different external subsystem types where possible. You will ensure that any test hard fails if it does not have a --env <env-file> settings. there are to be no hard coded test values, using the application environemnt/config routines to get test values (os.envirn->env files->test/config.yaml->test/defaults.yaml. SPECIFICALLY YOU WILL WRITE YOU TESTS TO USE THE API_SERVER code in all cases unless it cannot be done for a reason - YOU WILL NOT CODE AROUND USING THE REAL API_SERVER in ANY INSTANCE.
Test DATA should be as meaningful and representative as possible , aligne to the usecases, with fields filled with ctest content.You will ensure you run the tests one at a time, not batching intio a script - you will ensure that all outputs is visable to the terminal prompt so that it can be watch/monitored as it runs. You will closely monitor for a) stuck tests that timeout, No response, any errors or warnings, any code failings and interrupt / resolve. 
At the end you will Provide a summary table in md of all these tests, one row per test case, with summary of the test. with a URI/URL link to the test inputs/including paramaters, test output(s) and files, and the test log(s) for review and inspection.
Display to the terminal/console output for review.

Update the TESTS.md with your status/progress
