#pragma once

#include <maya/MPxCommand.h>

// Read-only Hermite refit. Return the maximum error followed by dense sample indices.
class MmdVmdScalarFit final : public MPxCommand {
public:
    static void* creator() { return new MmdVmdScalarFit(); }
    MStatus doIt(const MArgList& args) override;
};
