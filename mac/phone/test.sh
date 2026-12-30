#!/bin/bash
# The phone field's own code with our edits, without the app: test.sh <sources after routes.py>
set -e
here=$(cd "$(dirname "$0")" && pwd); from="$1/packages/PhoneInputComponents/Sources/PhoneInputComponents"; to=$(mktemp -d)
for one in AuthPhoneInputModel PhoneNumberFormatting TlkPhoneEntry TlkPhonePaste; do
  sed -e '/^import TelegramCore/d' -e '/^import PhoneNumberUtils/d' -e 's/^public //' -e 's/    public /    /' -e 's/private(set) //' "$from/$one.swift" > "$to/$one.swift"
done
swiftc -o "$to/run" "$here/main.swift" "$here/stand-in.swift" "$to"/*.swift
"$to/run"
