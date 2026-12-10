# [[ $- != *i* ]] && return

alias ls='ls --color=auto'
alias grep='grep --color=auto'

export CLICOLOR=1
export PS1="\[\e[1;32m\]\w\[\e[1;34m\]\n$\[\e[m\] "
export LSCOLORS=cxgxfxexbxegedabagacad
export EDITOR='vim'

export PATH="$HOME/Vibe/bin:$PATH"
export LLAMA_BASE_URL=http://127.0.0.1:8080
