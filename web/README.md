[← Emporium](../README.md)

# Pro rata credit calculator

[prorata.html](prorata.html) is a standalone browser page. Enter a monthly amount, the billing month and the days to credit. It uses the actual month length and rounds the final result to cents. For example, seven days of a $60 charge in a 30-day month gives $14.00.

## Run locally

Use a POSIX shell with curl and Python 3. Open [127.0.0.1:8765](http://127.0.0.1:8765/) on the same computer and press Ctrl+C to stop.

```sh
( d=$(mktemp -d) || exit 1; trap 'rm -rf "$d"' EXIT; trap 'exit 130' INT TERM HUP; curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/web/prorata.html -o "$d/index.html" && python3 -IB -m http.server 8765 --bind 127.0.0.1 --directory "$d" )
```

The preview serves only the temporary directory on loopback. It removes the downloaded page when the server exits normally or is interrupted. Calculations stay in the browser. For permanent hosting, serve the HTML file directly without PHP.
