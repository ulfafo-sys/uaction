#!/usr/bin/env fish
# check formatting, then lint
cargo fmt --check; and cargo clippy --all-targets $argv
