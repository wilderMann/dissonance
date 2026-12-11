"""Shared by all importers: the error shown to the user and the instruments a song can be written for."""
from i18n import Message


class ConvertError(Message, ValueError):
    """A problem with the input (shown to the user, translated)."""


INSTRUMENTS = ("guitar", "ukulele")
