#!/bin/bash
# wrapper: run FreeSurfer 8.2.0 (mri_synthseg) from the official container; arguments unchanged
exec /opt/singularity/4.2.2/bin/singularity exec --cleanenv \
  --env "FSLOUTPUTTYPE=${FSLOUTPUTTYPE:-NIFTI_GZ},OMP_NUM_THREADS=${OMP_NUM_THREADS:-1},OPENBLAS_NUM_THREADS=${OPENBLAS_NUM_THREADS:-1},MKL_NUM_THREADS=${MKL_NUM_THREADS:-1},ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=${ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS:-1},FS_LICENSE=/opt/fs_license.txt" \
  --bind /data1/test/readyneuro:/data1/test/readyneuro \
  --bind /data1/test/readyneuro/tools/ext1/freesurfer_license.txt:/opt/fs_license.txt:ro \
  /data1/test/readyneuro/tools/ext1/freesurfer_8.2.0.sif mri_synthseg "$@"
