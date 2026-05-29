import sys
import os

# Ensure the project root is in the Python path so it can find the agents module
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agents.data_generator import DataGenerationAgent


def run_data_generator_tests():
    print("🚀 Initializing Data Generation Agent Test Suite...\n")
    try:
        agent = DataGenerationAgent()
    except Exception as e:
        print(f"❌ Initialization Failed: {e}")
        return

    # Define a variety of standard test failure scenarios
    test_cases = [
        {
            "name": "Username Duplication Error",
            "context": "User signup flow. Database requires unique usernames.",
            "failed_fields": ["username"],
            "error_message": "SQLSTATE[23000]: Integrity constraint violation: 1062 Duplicate entry 'coder_praneeth' for key 'users_username_unique'",
        },
        {
            "name": "Password Strength Restriction",
            "context": "Account settings password reset form.",
            "failed_fields": ["password"],
            "error_message": "Validation Failed: Password must contain at least 1 uppercase letter, 1 special character, and be at least 10 characters long. Provided value 'secret123' failed.",
        },
        {
            "name": "Age Boundary Validation",
            "context": "Driver registration form validation. Must be legal age.",
            "failed_fields": ["date_of_birth", "age"],
            "error_message": "Error: Registration rejected. Applicant must be 18 years or older. Provided birth year calculation resulted in age 16.",
        },
    ]

    # Execute test scenarios
    passed_counts = 0
    for idx, case in enumerate(test_cases, 1):
        print(f"--- [Test Case {idx}: {case['name']}] ---")
        print(f"Error Fed to Agent: \"{case['error_message']}\"")

        try:
            remediation = agent.generate_remediation_data(
                test_context=case["context"],
                failed_fields=case["failed_fields"],
                error_message=case["error_message"],
            )

            # Basic structured assertions
            assert (
                remediation.rationale
            ), "Agent failed to provide a rationale string."
            assert isinstance(
                remediation.updated_fields, dict
            ), "Agent output fields are not in a valid dictionary format."
            assert len(remediation.updated_fields) >= len(
                case["failed_fields"]
            ), "Agent did not remediate all failed fields."

            print("✅ Evaluation: Structure and response format valid.")
            print(f"💡 Rationale: {remediation.rationale}")
            print(f"📦 Regenerated Fields: {remediation.updated_fields}\n")
            passed_counts += 1

        except AssertionError as ae:
            print(f"❌ Assertion Failed: {ae}\n")
        except Exception as e:
            print(f"❌ Runtime Exception Encountered: {e}\n")

    print("--------------------------------------------------")
    print(
        f"📊 Test Suite Summary: {passed_counts}/{len(test_cases)} Scenarios Processed Successfully."
    )


if __name__ == "__main__":
    run_data_generator_tests()