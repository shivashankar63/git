"""Exception types. The CLI turns any MiniGitError into 'error: ...' and a non-zero exit."""


class MiniGitError(Exception):
    exit_code = 1


class NotARepositoryError(MiniGitError):
    pass


class RepositoryExistsError(MiniGitError):
    pass


class InvalidObjectIdError(MiniGitError):
    pass


class ObjectNotFoundError(MiniGitError):
    pass


class CorruptObjectError(MiniGitError):
    pass


class InvalidRefError(MiniGitError):
    pass


class PathError(MiniGitError):
    pass


class DirtyWorkingTreeError(MiniGitError):
    pass


class MergeError(MiniGitError):
    pass
