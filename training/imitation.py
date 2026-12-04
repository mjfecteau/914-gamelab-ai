"""Train a compact fast policy from reviewed observation/action demonstrations."""
import argparse
import json
import time
from pathlib import Path


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--dataset",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True);parser.add_argument("--execute",action="store_true")
    args=parser.parse_args()
    rows=[json.loads(line) for line in args.dataset.read_text().splitlines() if line.strip()]
    if not rows or any(r.get("reviewed") is not True or r.get("rights")!="commercial_approved" for r in rows):
        raise SystemExit("Only reviewed, rights-approved demonstrations can train GameLab-1")
    train=[r for r in rows if r["split"]=="train"];valid=[r for r in rows if r["split"]=="validation"]
    if not train or not valid:raise SystemExit("Demonstrations need separate training and validation episodes")
    if {r["episode_id"] for r in train}&{r["episode_id"] for r in valid}:raise SystemExit("Episode leakage detected")
    if not args.execute:print(json.dumps({"status":"validated_not_trained","train":len(train),"validation":len(valid)}));return
    import torch
    torch.manual_seed(914);start=time.monotonic()
    input_size=len(train[0]["observation"]);actions=max(r["action"] for r in rows)+1
    model=torch.nn.Sequential(torch.nn.Linear(input_size,64),torch.nn.ReLU(),torch.nn.Linear(64,actions))
    x=torch.tensor([r["observation"] for r in train],dtype=torch.float32);y=torch.tensor([r["action"] for r in train])
    optimizer=torch.optim.Adam(model.parameters(),lr=1e-3)
    for _ in range(100):
        optimizer.zero_grad();loss=torch.nn.functional.cross_entropy(model(x),y);loss.backward();optimizer.step()
    vx=torch.tensor([r["observation"] for r in valid],dtype=torch.float32);vy=torch.tensor([r["action"] for r in valid])
    with torch.no_grad():accuracy=float((model(vx).argmax(1)==vy).float().mean())
    args.output.mkdir(parents=True,exist_ok=False)
    torch.save(model.state_dict(),args.output/"policy.pt")
    (args.output/"receipt.json").write_text(json.dumps({"initiative":"GameLab-1","method":"behavior_cloning",
        "input_size":input_size,"actions":actions,"validation_action_accuracy":accuracy,"seconds":time.monotonic()-start,
        "gameplay_performance":None,"status":"trained_not_gameplay_qualified"},indent=2))


if __name__=="__main__":main()
