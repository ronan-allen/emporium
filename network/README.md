[← Emporium](../README.md)

# Group public IP addresses by ASN

[get-asn.py](get-asn.py) groups addresses by the organization field returned by [IPinfo](https://ipinfo.io/). Requires curl and Python 3.10+. Each distinct public address is sent to IPinfo over HTTPS. Use addresses you are comfortable sharing with that service. Requests are subject to its rate limits.

## Addresses on the command line

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/network/get-asn.py) && python3 -IB -c "$src" 1.1.1.1 8.8.8.8 )
```

## Existing text file

Use one address per line in a UTF-8 file ending in `.txt`. The source file stays unchanged.

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/network/get-asn.py) && python3 -IB -c "$src" ips.txt )
```

Invalid addresses and failed lookups go to standard error. A nonzero exit status indicates at least one failed lookup.
