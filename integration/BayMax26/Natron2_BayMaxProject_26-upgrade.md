# What make_26_project.py did to ../BayMax/Natron2_BayMaxProject_20_fixed_switched.ntp, making Natron2_BayMaxProject_26.ntp (Natron 2.6)

## Input files, read from ../BayMax

Read1.filename: [Project]/Robot/Robot__####.exr -> [Project]/../BayMax/Robot/Robot__####.exr
Read3.filename: [Project]/Attic_By_JtMiller.jpg -> [Project]/../BayMax/Attic_By_JtMiller.jpg

## Upgrade (app.upgradeAllNodes())

Merge_Diffuse (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Merge_DiffuseColor (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Merge_Gloss (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Merge_GlossColor (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Merge_Diffuse_Glossy (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Merge_AddEye (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
HSVTool1 (HSVToolOFX, net.sf.openfx.HSVToolPlugin): upgraded from version 1 to version 2.
    New parameters, at their defaults: hueMaskInvert; saturationMaskInvert; brightnessMaskInvert; outputAlphaInvert
    Defaults changed: clampBlack (on in version 1, off in version 2)
Merge_FG_BG (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Transform1 (TransformOFX, net.sf.openfx.TransformPlugin): upgraded from version 1 to version 2.
    New parameters, at their defaults: deringing; extendEdges
    Defaults changed: downscaleFiltering (supersampling in version 1, exact in version 2)
Merge10 (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Crop2 (CropOFX, net.sf.openfx.CropPlugin): upgraded from version 1 to version 2.
    Defaults changed: blackOutside (off in version 1, on in version 2)
Blur2 (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
Merge12 (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Radial (RadialOFX, net.sf.openfx.Radial): upgraded from version 2 to version 3.
    Defaults changed: frameRangeFromSource (off in version 2, on in version 3); falloff (quadratic in version 2, smooth in version 3)
Merge11 (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Transform (TransformOFX, net.sf.openfx.TransformPlugin): upgraded from version 1 to version 2.
    New parameters, at their defaults: deringing; extendEdges
    Defaults changed: downscaleFiltering (supersampling in version 1, exact in version 2)
GodRays1 (GodRaysOFX, net.sf.openfx.GodRays): upgraded from version 1 to version 2.
    New parameters, at their defaults: deringing
    Defaults changed: black_outside (off in version 1, on in version 2)
Clamp1 (ClampOFX, net.sf.openfx.Clamp): upgraded from version 2 to version 3.
AddGodRays (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Blur5 (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
    Defaults changed: filter (gaussian in version 3, firgaussian in version 5)
MergeLight (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
MergeGlow (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Blur_Uniform (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
    Defaults changed: filter (gaussian in version 3, firgaussian in version 5)
MergeStreaks (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Blur_Streaks (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
    Defaults changed: filter (gaussian in version 3, firgaussian in version 5)
CropGodRays (CropOFX, net.sf.openfx.CropPlugin): upgraded from version 1 to version 2.
    Defaults changed: blackOutside (off in version 1, on in version 2)
Merge_Light (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
BlurWholeImage (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
    Defaults changed: filter (gaussian in version 3, firgaussian in version 5)
LensDistortion (LensDistortionOFX, net.sf.openfx.LensDistortion): upgraded from version 2 to version 5.
    New parameters, at their defaults: lens; anamorphicTwist; anamorphicScale; deringing; cropToFormat
    Defaults changed: direction (Distort in version 2, Undistort in version 5)
CropLens (CropOFX, net.sf.openfx.CropPlugin): upgraded from version 1 to version 2.
    Defaults changed: blackOutside (off in version 1, on in version 2)
RemoveUpperWindow (GradeOFX, net.sf.openfx.GradePlugin): upgraded from version 2 to version 3.
CamMove (TransformOFX, net.sf.openfx.TransformPlugin): upgraded from version 1 to version 2.
    New parameters, at their defaults: deringing; extendEdges
    Defaults changed: downscaleFiltering (supersampling in version 1, exact in version 2)
FinalCrop (CropOFX, net.sf.openfx.CropPlugin): upgraded from version 1 to version 2.
    Defaults changed: blackOutside (off in version 1, on in version 2)
Merge5 (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Ramp2 (RampOFX, net.sf.openfx.Ramp): upgraded from version 2 to version 3.
Merge_Mask (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Relight_Badge (GradeOFX, net.sf.openfx.GradePlugin): upgraded from version 2 to version 3.
Blur1 (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
    Defaults changed: filter (gaussian in version 3, firgaussian in version 5)
Shuffle_CopyAlpha (ShuffleOFX, net.sf.openfx.ShufflePlugin): upgraded from version 2 to version 4.
    Defaults changed: outputR (A.uk.co.thefoundry.OfxImagePlaneColour.R in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.R in version 4); outputG (A.uk.co.thefoundry.OfxImagePlaneColour.G in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.G in version 4); outputB (A.uk.co.thefoundry.OfxImagePlaneColour.B in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.B in version 4)
ZRemap_Normalize_Z.Grade1 (GradeOFX, net.sf.openfx.GradePlugin): upgraded from version 2 to version 3.
ZRemap_Normalize_Z.Invert1 (InvertOFX, net.sf.openfx.Invert): upgraded from version 2 to version 3.
Crop3 (CropOFX, net.sf.openfx.CropPlugin): upgraded from version 1 to version 2.
    Defaults changed: blackOutside (off in version 1, on in version 2)
Reset_Alpha_to_1 (ShuffleOFX, net.sf.openfx.ShufflePlugin): upgraded from version 2 to version 4.
    Defaults changed: outputR (A.uk.co.thefoundry.OfxImagePlaneColour.R in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.R in version 4); outputG (A.uk.co.thefoundry.OfxImagePlaneColour.G in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.G in version 4); outputB (A.uk.co.thefoundry.OfxImagePlaneColour.B in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.B in version 4)
SeNoise1 (SeNoise, net.sf.openfx.SeNoise): upgraded from version 1 to version 2.
Grade1 (GradeOFX, net.sf.openfx.GradePlugin): upgraded from version 2 to version 3.
Add_FG_Dust (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Add_BKG_Dust (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Transform2 (TransformOFX, net.sf.openfx.TransformPlugin): upgraded from version 1 to version 2.
    New parameters, at their defaults: deringing; extendEdges
    Defaults changed: downscaleFiltering (supersampling in version 1, exact in version 2)
Blur3 (BlurCImg, net.sf.cimg.CImgBlur): upgraded from version 3 to version 5.
    New parameters, at their defaults: quality
Add_Dust_in_Light (MergeOFX, net.sf.openfx.MergePlugin): upgraded from version 1 to version 3.
    New parameters, at their defaults: rangeFrom
Multiply_Dust_Intensity (MultiplyOFX, net.sf.openfx.MultiplyPlugin): upgraded from version 2 to version 3.
    Defaults changed: NatronOfxParamProcessA (off in version 2, on in version 3)
Shuffle1 (ShuffleOFX, net.sf.openfx.ShufflePlugin): upgraded from version 2 to version 4.
    Defaults changed: outputR (A.uk.co.thefoundry.OfxImagePlaneColour.R in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.R in version 4); outputG (A.uk.co.thefoundry.OfxImagePlaneColour.G in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.G in version 4); outputB (A.uk.co.thefoundry.OfxImagePlaneColour.B in version 2, B.uk.co.thefoundry.OfxImagePlaneColour.B in version 4)

## Adjustments (so that the upgraded nodes give the old output)

Shuffle1.outputR = 'A.uk.co.thefoundry.OfxImagePlaneColour.R': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Shuffle1.outputG = 'A.uk.co.thefoundry.OfxImagePlaneColour.G': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Shuffle1.outputB = 'A.uk.co.thefoundry.OfxImagePlaneColour.B': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Shuffle_CopyAlpha.outputR = 'A.uk.co.thefoundry.OfxImagePlaneColour.R': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Shuffle_CopyAlpha.outputG = 'A.uk.co.thefoundry.OfxImagePlaneColour.G': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Shuffle_CopyAlpha.outputB = 'A.uk.co.thefoundry.OfxImagePlaneColour.B': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Reset_Alpha_to_1.outputR = 'A.uk.co.thefoundry.OfxImagePlaneColour.R': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Reset_Alpha_to_1.outputG = 'A.uk.co.thefoundry.OfxImagePlaneColour.G': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Reset_Alpha_to_1.outputB = 'A.uk.co.thefoundry.OfxImagePlaneColour.B': Shuffle 4 takes its outputs from B by default, Shuffle 2 from A, the only input connected
Shuffle1.outputA = '0': setting outputR to A also set outputA to A.A
Shuffle_CopyAlpha.outputA = 'A.Composite.Combined.A': setting outputR to A also set outputA to A.A
Reset_Alpha_to_1.outputA = '1': setting outputR to A also set outputA to A.A
Transform1.downscaleFiltering = 'supersampling': Transform 2 filters a downscale exactly by default, Transform 1 by supersampling
Transform.downscaleFiltering = 'supersampling': Transform 2 filters a downscale exactly by default, Transform 1 by supersampling
CamMove.downscaleFiltering = 'supersampling': Transform 2 filters a downscale exactly by default, Transform 1 by supersampling
Transform2.downscaleFiltering = 'supersampling': Transform 2 filters a downscale exactly by default, Transform 1 by supersampling
Crop2.blackOutside = False: Crop 2 adds a black border by default, Crop 1 did not
CropGodRays.blackOutside = False: Crop 2 adds a black border by default, Crop 1 did not
CropLens.blackOutside = False: Crop 2 adds a black border by default, Crop 1 did not
FinalCrop.blackOutside = False: Crop 2 adds a black border by default, Crop 1 did not
Crop3.blackOutside = False: Crop 2 adds a black border by default, Crop 1 did not
Radial.falloff = 'quadratic': Radial 3 has a smooth falloff by default, Radial 2 a quadratic one
GodRays1.black_outside = False: GodRays 2 adds a black border by default, GodRays 1 did not
Blur5.filter = 'gaussian': BlurCImg 5 uses the FIR Gaussian filter by default, BlurCImg 3 the recursive Gaussian
Blur_Uniform.filter = 'gaussian': BlurCImg 5 uses the FIR Gaussian filter by default, BlurCImg 3 the recursive Gaussian
Blur_Streaks.filter = 'gaussian': BlurCImg 5 uses the FIR Gaussian filter by default, BlurCImg 3 the recursive Gaussian
BlurWholeImage.filter = 'gaussian': BlurCImg 5 uses the FIR Gaussian filter by default, BlurCImg 3 the recursive Gaussian
Blur1.filter = 'gaussian': BlurCImg 5 uses the FIR Gaussian filter by default, BlurCImg 3 the recursive Gaussian
HSVTool1.clampBlack = True: HSVTool 2 does not clamp negative values by default, HSVTool 1 did
LensDistortion.direction = 'Distort': LensDistortion 5 undistorts by default, LensDistortion 2 distorted
Multiply_Dust_Intensity.NatronOfxParamProcessA = False: Multiply 3 also multiplies alpha by default, Multiply 2 did not
LensDistortion.useRoD = True: LensDistortion 5 distorts over the format of Source and ignores Asymmetric with a Spherical lens: distort over the RoD, as LensDistortion 2, with an Anamorphic lens and no crop
LensDistortion.lens = 'anamorphic': LensDistortion 5 distorts over the format of Source and ignores Asymmetric with a Spherical lens: distort over the RoD, as LensDistortion 2, with an Anamorphic lens and no crop
LensDistortion.cropToFormat = False: LensDistortion 5 distorts over the format of Source and ignores Asymmetric with a Spherical lens: distort over the RoD, as LensDistortion 2, with an Anamorphic lens and no crop
RemoveUpperWindow.premult = False: Grade 3 leaves alpha unprocessed with (Un)premult on, Grade 2 graded it: the same output with (Un)premult off
Relight_Badge.premult = False: Grade 3 leaves alpha unprocessed with (Un)premult on, Grade 2 graded it: the same output with (Un)premult off
SeNoise1.XRotate = 117.0: SeNoise 2 samples the noise on another plane: the same plane as SeNoise 1 with X Rotate 27, Y Rotate 27
SeNoise1.YRotate = -27.0: SeNoise 2 samples the noise on another plane: the same plane as SeNoise 1 with X Rotate 27, Y Rotate 27
SeNoise1.transformRotate = 90.0: SeNoise 2 samples the noise on another plane: the same plane as SeNoise 1 with X Rotate 27, Y Rotate 27
SeNoise1.transformTranslate = (-751.0, 209.0): SeNoise 2 samples the noise on another plane: the same plane as SeNoise 1 with X Rotate 27, Y Rotate 27
GodRays1.fromColor = (3.0058, 3.0058, 3.0058, 3.1046): GodRays 2 interpolates the colours geometrically, GodRays 1 by a power mean: the geometric colours closest to the old ones
GodRays1.toColor = (0.0596, 0.0596, 0.0596, 1.1983): GodRays 2 interpolates the colours geometrically, GodRays 1 by a power mean: the geometric colours closest to the old ones
GodRays1.gamma = (1.0, 1.0, 1.0, 1.0): GodRays 2 interpolates the colours geometrically, GodRays 1 by a power mean: the geometric colours closest to the old ones
Radial.bottomLeft = (-0.4, -0.6): Radial 3 computes the Softness at the pixel centre, Radial 2 at the corner nearest to the centre: the closest ellipse, slightly larger
Radial.size = (960.8, 541.2): Radial 3 computes the Softness at the pixel centre, Radial 2 at the corner nearest to the centre: the closest ellipse, slightly larger
Radial.softness = 0.998: Radial 3 computes the Softness at the pixel centre, Radial 2 at the corner nearest to the centre: the closest ellipse, slightly larger
Relight_Badge: multiply R, G, B = the square of multiply A, as Grade 2 with (Un)premult gave on an alpha above 0 (legacy parity)

## Nodes inside PyPlugs not at the latest version of their plug-in

The PyPlug's script makes these nodes, with the versions it names.

LightWrap.Keyer1 (net.sf.openfx.KeyerPlugin): version 1, latest 2
LightWrap.Premult1 (net.sf.openfx.Premult): version 2, latest 3
LightWrap.BGBlur (net.sf.cimg.CImgBlur): version 4, latest 5
LightWrap.Premult2 (net.sf.openfx.Premult): version 2, latest 3
LightWrap.FGBlur (net.sf.cimg.CImgBlur): version 4, latest 5
LightWrap.Diffuse (net.sf.cimg.CImgBlur): version 4, latest 5
LightWrap.Intensity (net.sf.openfx.MultiplyPlugin): version 2, latest 3
LightWrap.ColorCorrect1 (net.sf.openfx.ColorCorrectPlugin): version 2, latest 3
