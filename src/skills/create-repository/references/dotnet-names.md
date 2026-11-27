# Reserved .NET names in repo-templates v1.0.6

## C# namespace segments

The generator checks these names case-sensitively in the .NET project name
and in API and Worker namespace segments. The first named API and Worker in
each group pass through the same namespace check.

```text
__arglist __makeref __reftype __refvalue abstract as base bool break byte
case catch char checked class const continue decimal default delegate
do double else enum event explicit extern false finally fixed
float for foreach goto if implicit in int interface internal
is lock long namespace new null object operator out override
params private protected public readonly ref return sbyte sealed short
sizeof stackalloc static string struct switch this throw true try
typeof uint ulong unchecked unsafe ushort using virtual void volatile
while
```

## Named .NET components

Compare each complete named component against this set case-insensitively.
This rule applies to every named .NET component, including Unity projects.

```text
abstract addhandler addressof alias andalso as assembly async await base
bool boolean break byref byte byval call case catch char
checked class console const continue decimal declare default delegate dim
do double each else elseif end enum erase error event
explicit extern false finally fixed float for foreach friend function
get gettype global goto handles if implements implicit imports in
inherits int integer interface internal is let lib like lock
long loop me mod module mustinherit mustoverride mybase myclass namespace
new next not nothing object operator option or orelse out
overloads overrides params partial path private program property protected public
readonly ref return sbyte sealed select set shadows shared short
single static step stop string struct structure sub switch synclock
system task then this throw true try typeof uint ulong
unchecked unsafe ushort using virtual void volatile wend when while
with withevents writeonly yield
```

