#pragma once

#include <maya/MPxCommand.h>

// Read-only world-to-local decomposition for a block of runtime bake frames.
class MmdVmdLocalChannels final : public MPxCommand {
public:
    static void* creator() { return new MmdVmdLocalChannels(); }
    MStatus doIt(const MArgList& args) override;
};
