# Replaces the contrib runtime hook for nltk, which imports nltk at engine start (about 1-2 s) only to add a data
# folder. VoiceGen never uses nltk data; the Thai text processor (TLTK) only needs nltk's tagger class, imported
# the first time a Thai voice speaks.
