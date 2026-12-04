"""PPO/DQN registry and adapter training entry point.

The toy environment validates plumbing only. Production gameplay needs a verified
Gymnasium game adapter whose reward cannot be rewritten by the policy.
"""
import argparse
import json
import time
from pathlib import Path


def make_delivery_env():
    import gymnasium as gym
    import numpy as np
    from gymnasium import spaces

    class DeliveryEnv(gym.Env):
        metadata={"render_modes":[]}
        def __init__(self):
            self.action_space=spaces.Discrete(3)
            self.observation_space=spaces.Box(-1,1,shape=(4,),dtype=np.float32)
            self.position=0;self.goal=0;self.steps=0
        def observation(self):return np.array([self.position/10,self.goal/10,(self.goal-self.position)/20,self.steps/100],dtype=np.float32)
        def reset(self,seed=None,options=None):
            super().reset(seed=seed);self.position=0;self.goal=int(self.np_random.choice([-8,8]));self.steps=0
            return self.observation(),{}
        def step(self,action):
            before=abs(self.goal-self.position);self.position=max(-10,min(10,self.position+int(action)-1));self.steps+=1
            done=self.position==self.goal;reward=1.0 if done else .05*(before-abs(self.goal-self.position))-.01
            return self.observation(),reward,done,self.steps>=100,{"completed":done}
    return DeliveryEnv()


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--algorithm",choices=["ppo","dqn"],required=True)
    parser.add_argument("--output",type=Path,required=True);parser.add_argument("--timesteps",type=int,default=2048)
    parser.add_argument("--execute-toy-plumbing-check",action="store_true")
    args=parser.parse_args()
    if not args.execute_toy_plumbing_check:
        raise SystemExit("No training started. Supply a real game adapter, or explicitly request the labelled toy plumbing check.")
    from stable_baselines3 import PPO,DQN
    from stable_baselines3.common.env_checker import check_env
    from stable_baselines3.common.evaluation import evaluate_policy
    env=make_delivery_env();check_env(env);start=time.monotonic()
    cls=PPO if args.algorithm=="ppo" else DQN
    model=cls("MlpPolicy",env,seed=914,device="cpu",verbose=0)
    model.learn(total_timesteps=args.timesteps)
    mean,std=evaluate_policy(model,env,n_eval_episodes=20,deterministic=True)
    args.output.mkdir(parents=True,exist_ok=False);model.save(args.output/"policy")
    receipt={"scope":"synthetic plumbing check, not 914 game performance","algorithm":args.algorithm,
             "timesteps":args.timesteps,"mean_return":mean,"std_return":std,"seconds":time.monotonic()-start,
             "commercial_gameplay_qualified":False}
    (args.output/"receipt.json").write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt,indent=2))


if __name__=="__main__":main()
