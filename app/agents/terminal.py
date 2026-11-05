"""Interactive terminal client for V2 agent tasks."""
import argparse, requests

def main():
    p=argparse.ArgumentParser(); p.add_argument("prompt", nargs="*", help="Task prompt; omit to enter interactively")
    p.add_argument("--url", default="http://127.0.0.1:8000"); args=p.parse_args()
    prompt=" ".join(args.prompt).strip() or input("Describe the Shorts agent task: ").strip()
    r=requests.post(args.url+"/api/v2/agent/tasks",json={"prompt":prompt},timeout=30); r.raise_for_status(); task=r.json(); print("Queued:",task["task_id"])
    print("Poll status:",args.url+"/api/v2/agent/tasks/"+task["task_id"])
if __name__ == "__main__": main()
