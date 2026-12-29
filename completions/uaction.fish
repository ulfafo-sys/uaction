# Fish completions for uaction.
# Install: copy or symlink to ~/.config/fish/completions/<command>.fish, where <command>
# is whatever you call the launcher (e.g. uact.fish for `uact`). Fish only loads the file
# whose name matches the command, and this file takes the command name from its own name.

# Command name from this file's name: .../uact.fish -> uact
set -l __uaction_cmd "uaction"

# Where the cursor is: prints "options" before the first action (options and action names
# are both valid), "init" after --init (options and languages are valid), "action" right
# after a comma separator, and "args" inside an action's arguments. A separator is a word that is "," or ends in "," (but not ",,").
function __uaction_position
    set -l tokens (commandline -opc)
    set -e tokens[1] # the command name
    set -l state options
    set -l skip_next 0
    for t in $tokens
        if test $skip_next = 1
            set skip_next 0
            continue
        end
        if test $state = init
            string match -q -- '-*' $t; or continue # a language
            set state options
        end
        if test $state = options
            switch $t
                case -i --init
                    set state init
                    continue
                case -c --config -t --timeout -N --new -r --remove # options that take a value
                    set skip_next 1
                    continue
                case '-*'
                    continue
            end
        end
        # t is an action name or an argument
        if test "$t" = ,; or begin; string match -q -- '*,' $t; and not string match -q -- '*,,' $t; end
            set state action
        else
            set state args
        end
    end
    echo $state
end

function __uaction_needs_action
    contains -- (__uaction_position) options action
end

function __uaction_before_first_action
    contains -- (__uaction_position) options init
end

function __uaction_needs_language
    test (__uaction_position) = init
end

# Languages --init has template actions for.
function __uaction_languages
    set -l tokens (commandline -opc)
    $tokens[1] --complete-languages 2>/dev/null
end

# Ask the runner for "name<TAB>description" lines, passing on any --config given.
# It runs the command typed on the line, so it works whatever the launcher is called.
function __uaction_actions
    set -l tokens (commandline -opc)
    set -l cfg
    for i in (seq 2 (count $tokens))
        switch $tokens[$i]
            case -c --config
                if test $i -lt (count $tokens)
                    set cfg --config $tokens[(math $i + 1)]
                end
            case '--config=*'
                set cfg $tokens[$i]
        end
    end
    $tokens[1] $cfg --complete 2>/dev/null
end

# Action names, with descriptions from [actions.<name>] in the config.
complete -c $__uaction_cmd -n __uaction_needs_action -f -a '(__uaction_actions)'

# Languages, after --init.
complete -c $__uaction_cmd -n __uaction_needs_language -f -a '(__uaction_languages)' -d 'Template language'

# Options (only before the first action name).
complete -c $__uaction_cmd -n __uaction_before_first_action -s l -l list -d 'List available actions'
complete -c $__uaction_cmd -n __uaction_before_first_action -s v -l verbose -d 'Show command and timing'
complete -c $__uaction_cmd -n __uaction_before_first_action -s n -l dry-run -d 'Show what would run'
complete -c $__uaction_cmd -n __uaction_before_first_action -s k -l keep-going -d 'Run the rest if one action fails'
complete -c $__uaction_cmd -n __uaction_before_first_action -s i -l init -d 'Set up this folder for uaction'
complete -c $__uaction_cmd -n __uaction_before_first_action -s N -l new -x -d 'Create a new action script'
complete -c $__uaction_cmd -n __uaction_before_first_action -s r -l remove -x -a '(__uaction_actions)' -d 'Delete an action script'
complete -c $__uaction_cmd -n __uaction_before_first_action -l as-root -d 'Run as root with sudo (asks first)'
complete -c $__uaction_cmd -n __uaction_before_first_action -l yes -d 'Skip confirmation'
complete -c $__uaction_cmd -n __uaction_before_first_action -s t -l timeout -x -d 'Kill after N seconds'
complete -c $__uaction_cmd -n __uaction_before_first_action -s c -l config -r -F -d 'Use this config file'
complete -c $__uaction_cmd -n __uaction_before_first_action -s h -l help -d 'Show help'
