import sys
import os

# Make sure sibling modules (web_app, FakeOs) import correctly on Replit
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import web_app
    web_app.main()
