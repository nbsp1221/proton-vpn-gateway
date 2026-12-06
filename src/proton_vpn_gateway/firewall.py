"""Generate the gateway's nftables policy for startup and route changes."""

import os
import subprocess


def ruleset(*, ready: bool = False, proxy: bool = False) -> str:
    transit = os.environ["TRANSIT_INTERFACE"]
    input_rules = []
    forward_rules = []

    if not (ready and proxy):
        input_rules.append('iifname != "lo" tcp dport 8888 drop')
    if ready:
        forward_rules.extend(
            (
                f'iifname "{transit}" oifname "sbtun" accept',
                f'iifname "sbtun" oifname "{transit}" accept',
            )
        )
    else:
        input_rules.append(f'iifname "{transit}" meta l4proto {{ udp, tcp }} th dport 53 drop')

    # Replace only our table in one transaction. Use add+delete for Linux 5.15 and 6.1.
    return "\n".join(
        [
            "add table inet gateway",
            "delete table inet gateway",
            "table inet gateway {",
            "    chain input {",
            "        type filter hook input priority filter; policy accept;",
            *("        " + rule for rule in input_rules),
            "    }",
            "    chain forward {",
            "        type filter hook forward priority filter; policy drop;",
            *("        " + rule for rule in forward_rules),
            "    }",
            "}",
            "",
        ]
    )


if __name__ == "__main__":
    subprocess.run(["nft", "-f", "-"], input=ruleset(), text=True, check=True)
