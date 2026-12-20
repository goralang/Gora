package parser

import (
	"net/netip"
	"net/url"
	"regexp"
	"strconv"
	"strings"
)

var dnsLabel = regexp.MustCompile(`^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`)

// corsOrigin converts a configured HTTP(S) authority to the form sent by
// browsers. The runtime only compares exact strings against this list.
func corsOrigin(raw string) string {
	for i := 0; i < len(raw); i++ {
		if raw[i] >= 128 {
			return ""
		}
	}
	u, err := url.Parse(raw)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.User != nil || u.Host == "" ||
		u.Path != "" || strings.ContainsAny(raw, "?#%") || strings.HasSuffix(u.Host, ":") {
		return ""
	}
	host := strings.ToLower(u.Hostname())
	if strings.HasPrefix(u.Host, "[") {
		addr, err := netip.ParseAddr(host)
		if err != nil || !addr.Is6() || addr.Is4In6() {
			return ""
		}
		host = "[" + addr.String() + "]"
	} else {
		if len(host) > 253 {
			return ""
		}
		labels := strings.Split(host, ".")
		for _, label := range labels {
			if !dnsLabel.MatchString(label) {
				return ""
			}
		}
		// Reject ambiguous forms such as 127.1 and numeric hostnames.
		if strings.Trim(labels[len(labels)-1], "0123456789") == "" {
			if _, err := netip.ParseAddr(host); err != nil {
				return ""
			}
		}
	}
	if port := u.Port(); port != "" {
		n, err := strconv.ParseUint(port, 10, 16)
		if err != nil || n == 0 {
			return ""
		}
		if !(u.Scheme == "https" && n == 443 || u.Scheme == "http" && n == 80) {
			host += ":" + strconv.Itoa(int(n))
		}
	}
	return u.Scheme + "://" + host
}
