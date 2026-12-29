# Bash completions for uaction.
# Install: copy or symlink to ~/.local/share/bash-completion/completions/<command>, where
# <command> is whatever you call the launcher (e.g. `uact`). bash-completion loads the file
# named after the command, and this file takes the command name from its own name.
# Or source it from ~/.bashrc; then it completes `uaction`, and you can add other names
# with `complete -F _uaction uact`.

# Where the cursor is: prints "options" before the first action (options and action names
# are both valid), "init" after --init (options and languages are valid), "action" right
# after a comma separator, and "args" inside an action's arguments. A separator is a word that is "," or ends in "," (but not ",,").
# Reads the words before the cursor from the array _uaction_words.
_uaction_position() {
    local state=options skip_next=0 t
    for t in "${_uaction_words[@]:1}"; do
        if ((skip_next)); then
            skip_next=0
            continue
        fi
        if [[ $state == init ]]; then
            [[ $t == -* ]] || continue # a language
            state=options
        fi
        if [[ $state == options ]]; then
            case $t in
                -i | --init)
                    state=init
                    continue
                    ;;
                -c | --config | -t | --timeout | -N | --new | -r | --remove) # options that take a value
                    skip_next=1
                    continue
                    ;;
                -*) continue ;;
            esac
        fi
        # t is an action name or an argument
        if [[ $t == , || ($t == *, && $t != *,,) ]]; then
            state=action
        else
            state=args
        fi
    done
    printf '%s\n' "$state"
}

# Ask the runner for action names, passing on any --config given. It runs the command
# typed on the line, so it works whatever the launcher is called.
_uaction_actions() {
    local cfg=() i n=${#_uaction_words[@]}
    for ((i = 1; i < n; i++)); do
        case ${_uaction_words[i]} in
            -c | --config)
                ((i + 1 < n)) && cfg=(--config "${_uaction_words[i + 1]}")
                ;;
            --config=*) cfg=("${_uaction_words[i]}") ;;
        esac
    done
    # "name<TAB>description" lines; bash can't show descriptions, so keep the names.
    "${_uaction_words[0]}" "${cfg[@]}" --complete 2>/dev/null | cut -f1
}

# Add the lines of $1 that start with $2 to COMPREPLY. Names may contain spaces.
_uaction_add_matching() {
    local line
    while IFS= read -r line; do
        [[ -n $line && $line == "$2"* ]] && COMPREPLY+=("$line")
    done <<<"$1"
}

_uaction() {
    local cur prev words cword
    if declare -F _init_completion >/dev/null; then
        # Keep --config=FILE as one word.
        _init_completion -n = || return
    else
        words=("${COMP_WORDS[@]}")
        cword=$COMP_CWORD
        cur=${COMP_WORDS[COMP_CWORD]}
        prev=${COMP_WORDS[COMP_CWORD - 1]}
    fi
    COMPREPLY=()

    local _uaction_words=("${words[@]:0:cword}")
    local position
    position=$(_uaction_position)

    if [[ $position == init && $cur != -* ]]; then
        _uaction_add_matching "$("${words[0]}" --complete-languages 2>/dev/null)" "$cur"
        return
    fi

    if [[ $position == options || $position == init ]]; then
        # The value of an option that takes one.
        case $prev in
            -c | --config)
                compopt -o filenames 2>/dev/null
                mapfile -t COMPREPLY < <(compgen -f -- "$cur")
                return
                ;;
            -t | --timeout | -N | --new)
                return # a number, or a new name: nothing to offer
                ;;
            -r | --remove)
                _uaction_add_matching "$(_uaction_actions)" "$cur"
                return
                ;;
        esac
        case $cur in
            --config=*)
                compopt -o filenames 2>/dev/null
                local f
                while IFS= read -r f; do
                    COMPREPLY+=("--config=$f")
                done < <(compgen -f -- "${cur#--config=}")
                return
                ;;
            -*)
                mapfile -t COMPREPLY < <(compgen -W '-l --list -v --verbose -n --dry-run
                    -k --keep-going -i --init -N --new -r --remove --as-root --yes
                    -t --timeout -c --config -h --help' -- "$cur")
                return
                ;;
        esac
    fi

    if [[ $position == options || $position == action ]]; then
        _uaction_add_matching "$(_uaction_actions)" "$cur"
        return
    fi

    # Inside an action's arguments: complete file names.
    compopt -o default 2>/dev/null || mapfile -t COMPREPLY < <(compgen -f -- "$cur")
}

# Command name from this file's name: .../uact -> uact, .../uaction.bash -> uaction.
_uaction_cmd=${BASH_SOURCE[0]##*/}
_uaction_cmd=${_uaction_cmd%.bash}
_uaction_cmd=${_uaction_cmd#_}
complete -F _uaction uaction
if [[ -n $_uaction_cmd && $_uaction_cmd != uaction ]]; then
    complete -F _uaction "$_uaction_cmd"
fi
unset _uaction_cmd
