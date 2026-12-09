import sys
import platform

print("=" * 50)
print("PEMZI CFO DEVELOPMENT ENVIRONMENT")
print("=" * 50)

print("Python Version:", sys.version)
print("Python Path:", sys.executable)
print("Operating System:", platform.system())
print("Environment:", sys.prefix)

assert "pemzi_cfo" in sys.prefix.lower(), "Wrong environment selected"

print("\nSUCCESS: PEMZI Python environment is operational.")