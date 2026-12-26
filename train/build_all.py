"""Everything after the encoder, with the GPU for the naming step. `precall site` does the same on a CPU."""
import argparse

from embed import load

from precall import faults

args = argparse.ArgumentParser()
args.add_argument("--weights", default="encoder")
args.add_argument("--steps", nargs="*", default=["assign", "name", "cars", "field"])
args = args.parse_args()
if __name__ == "__main__":
    if "assign" in args.steps:
        print(faults.assign().height, flush=True)
    if "name" in args.steps:
        encoder = load(args.weights)
        faults.summarise(lambda t: encoder.encode(t, dim=256, length=24, batch=2048))
    if "cars" in args.steps:
        faults.write_site()
    if "field" in args.steps:
        faults.write_field()
