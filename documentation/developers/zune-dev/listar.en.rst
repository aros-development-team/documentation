ListAR.mcc
==========

Superclass: List.mui

ListAR.mcc is an AROS-specific subclass of List.mui that manages the
ownership and lifecycle of images used in list entries. Include
``<zune/listar.h>`` and create the list with ``ListARObject`` or
``MUI_NewObject(MUIC_ListAR, ...)``. The inherited List.mui interface
is unchanged.

Registering images
------------------

Call ``MUIM_ListAR_RegisterImage`` with a detached passive Area object
and a caller-selected ``ULONG`` index. Index zero is valid. Register
images before setup or after cleanup. A successful call transfers
exclusive ownership to ListAR; a failed call leaves ownership with the
caller. Duplicate indices and objects within the same list are rejected.
Do not share an owned image with another list or register it through the
legacy List image API. Keep any borrowed image source data valid until
image disposal.

Displaying images
-----------------

Call ``MUIM_ListAR_GetImage`` with the registered index to obtain an
opaque ``IPTR`` handle for List display text. A zero result means the
image is unavailable. The list must be set up and not undergoing a
lifecycle mutation. A failed image setup does not prevent the list from
being set up; the image can become available on the next setup cycle.

Obtain the handle in the display hook instead of caching it in the entry
model. The following example fragments assume an existing ListAR object,
a detached image, and a writable display buffer. The buffer must remain
valid for the display hook's consumer. The application supplies the
normal List display hook and window lifecycle.

Before setup::

    if (!DoMethod(list, MUIM_ListAR_RegisterImage, (IPTR)image, (ULONG)0))
    {
        MUI_DisposeObject(image);
        /* Handle registration failure. */
    }

In the display hook, with a writable character array named text::

    IPTR handle = DoMethod(list, MUIM_ListAR_GetImage, (ULONG)0);

    if (handle)
        snprintf(text, sizeof(text), "\033O[%08lx] Item",
            (unsigned long)handle);
    else
        snprintf(text, sizeof(text), "Item");

The example uses the List image escape sequence on pc-i386. Include
``<stdio.h>`` for ``snprintf``. Do not delete the managed handle or
interpret it as an object pointer. Discard display strings containing
handles before cleanup and regenerate them after setup.

Lifecycle and restrictions
--------------------------

Cleanup invalidates the handles but retains the registered image objects.
A later setup creates new handles. Disposal releases the adapters and
owned images. There is no public unregister or replacement method.

Call methods from the task that owns the GUI. Image callbacks must not
mutate or dispose the list during lifecycle operations. A passive image
whose setup fails must unwind its own partial initialization.
