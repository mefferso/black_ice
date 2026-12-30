"""Package the exact deployed forecast bytes with a small issuance manifest."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import gzip
import json
from pathlib import Path
import tarfile

from blackice.sources import utc


def package(source, destination, revision, run, published_at):
    payload = source.read_bytes()
    forecast = json.loads(payload)
    issued = utc(forecast["generated_at"])
    if forecast["research_guidance"] is not True or not forecast["points"]:
        raise ValueError("Expected an experimental forecast publication")
    hours = forecast["points"][0]["hours"]
    manifest = dict(
        forecast_sha256=sha256(payload).hexdigest(), git_revision=revision, workflow_run=run,
        generated_at=issued.isoformat(), pages_deployed_at=utc(published_at).isoformat(),
        first_interval_start=hours[0]["interval_start"], last_state_time=hours[-1]["state_time"],
        model_version=forecast["model_version"], schema=forecast["schema"],
        configuration=forecast["configuration"], readiness=forecast["readiness"]["status"],
    )

    destination.mkdir(parents=True, exist_ok=True)
    cycle = issued.strftime("%Y%m%dT%H%M%S%fZ")
    archive = destination / f"forecast-{cycle}.tar.gz"
    with archive.open("xb") as target, gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w|") as bundle:
            for name, content in (
                ("forecast.json", payload),
                ("manifest.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()),
            ):
                entry = tarfile.TarInfo(name)
                entry.size = len(content)
                bundle.addfile(entry, BytesIO(content))
    return archive, issued.strftime("%Y-%m")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("forecast", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--published-at", required=True)
    args = parser.parse_args()
    archive, month = package(args.forecast, args.destination, args.revision, args.run, args.published_at)
    print(f"archive={archive}\nmonth={month}")


if __name__ == "__main__":
    main()
