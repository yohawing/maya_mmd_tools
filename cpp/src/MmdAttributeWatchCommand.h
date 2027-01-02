#pragma once

#include <maya/MPxCommand.h>

// Report whether an attribute of the given nodes was edited.
//
//   mmdAttributeWatch "start" <uuid>...   returns the id of a new watch
//   mmdAttributeWatch "edited" <id>       returns whether an edit was seen
//   mmdAttributeWatch "stop" <id>
//
// Maya also sends the attribute message for every evaluated plug. Dropping
// those here avoids entering Python for each of them.
class MmdAttributeWatchCommand final : public MPxCommand {
public:
    static void* creator() { return new MmdAttributeWatchCommand(); }
    static void stopAll();
    MStatus doIt(const MArgList& args) override;
    bool isUndoable() const override { return false; }
};
