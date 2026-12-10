"""Generate the gateway's nftables policy for startup and route changes."""

import os
import subprocess


def ruleset(*, ready: bool = False, proxy: bool = False) -> str:
    transit = os.environ["TRANSIT_INTERFACE"]
    input_rules = []
    output_rules = []
    prerouting_rules = []
    forward_rules = []

    if not (ready and proxy):
        input_rules.append('iifname != "lo" tcp dport 8888 drop')
        output_rules.append('oifname != "lo" tcp sport 8888 drop')
    if ready:
        forward_rules.extend(
            (
                f'iifname "{transit}" oifname "sbtun" accept',
                f'iifname "sbtun" oifname "{transit}" accept',
            )
        )
    else:
        # Filter transit before auto_redirect can deliver it to a local listener.
        prerouting_rules.append(f'iifname "{transit}" drop')
        # A local socket can still send replies on an established connection.
        output_rules.append(f'oifname "{transit}" drop')

    # Replace only our table in one transaction. Use add+delete for Linux 5.15 and 6.1.
    return "\n".join(
        [
            "add table inet gateway",
            "delete table inet gateway",
            "table inet gateway {",
            "    chain prerouting {",
            "        type filter hook prerouting priority raw; policy accept;",
            *("        " + rule for rule in prerouting_rules),
            "    }",
            "    chain input {",
            "        type filter hook input priority filter; policy accept;",
            *("        " + rule for rule in input_rules),
            "    }",
            "    chain output {",
            "        type filter hook output priority filter; policy accept;",
            *("        " + rule for rule in output_rules),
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
