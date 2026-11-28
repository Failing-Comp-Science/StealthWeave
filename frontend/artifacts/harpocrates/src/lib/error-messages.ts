/**
 * Comprehensive StegoErrorCode and error handling dictionary.
 * Maps backend error codes, HTTP errors, and client errors to user-friendly,
 * actionable titles, explanations, and recovery hints.
 */
import { StegoApiError } from "@/lib/stego-api";

export interface FormattedError {
  title: string;
  message: string;
  actionableHint?: string;
  isRetryable: boolean;
}

const ERROR_MAP: Record<string, { title: string; message: string; hint?: string; retryable?: boolean }> = {
  // --- Cover & Input Validation ---
  COVER_TYPE_UNSUPPORTED: {
    title: "Unsupported Carrier Format",
    message: "The selected carrier file format is not supported by Harpocrates.",
    hint: "Use a PNG, JPEG, WEBP, or BMP image.",
    retryable: false,
  },
  PAYLOAD_TYPE_INVALID: {
    title: "Invalid Payload Type",
    message: "The chosen payload type is not recognized by the steganographic engine.",
    hint: "Select text message, text document, or image payload.",
    retryable: false,
  },
  PAYLOAD_COMBO_INVALID: {
    title: "Incompatible Carrier & Payload",
    message: "This carrier format cannot conceal the selected payload format.",
    hint: "Image carriers can conceal text messages, documents (.txt, .md, .html), or images.",
    retryable: false,
  },
  PRESET_INVALID: {
    title: "Invalid Preset",
    message: "The requested carrier preset is not supported.",
    hint: "Use the default Lossless preset.",
    retryable: false,
  },
  UPLOAD_EMPTY: {
    title: "Empty File Uploaded",
    message: "The file you selected contains zero bytes.",
    hint: "Please select a valid, non-empty file from your device.",
    retryable: false,
  },
  UPLOAD_TOO_LARGE: {
    title: "File Exceeds Size Limit",
    message: "The uploaded file is larger than the maximum allowed upload limit.",
    hint: "Please choose a smaller file or reduce image resolution.",
    retryable: false,
  },

  // --- Payload Assembly ---
  PAYLOAD_MISSING: {
    title: "No Payload Provided",
    message: "Please enter a message or choose a file to conceal before encoding.",
    hint: "Type a message in the text box or drop a file in step 03.",
    retryable: false,
  },
  PAYLOAD_TOO_LARGE: {
    title: "Payload Exceeds Carrier Capacity",
    message: "The payload is larger than the available capacity of this carrier.",
    hint: "Select a higher-resolution cover image or reduce your payload size.",
    retryable: false,
  },

  // --- Image Processing ---
  IMAGE_FILE_EMPTY: {
    title: "Empty Image File",
    message: "The image file contains zero bytes or could not be opened.",
    hint: "Please choose a valid PNG, JPG, or BMP file.",
    retryable: false,
  },
  IMAGE_FORMAT_UNSUPPORTED: {
    title: "Unsupported Image Format",
    message: "The image format is not supported for steganographic embedding.",
    hint: "Convert the image to PNG, JPEG, WEBP, or BMP before uploading.",
    retryable: false,
  },
  IMAGE_DECODE_FAILED: {
    title: "Image Decoding Failed",
    message: "The browser or server could not decode the image pixels.",
    hint: "The file might be corrupted or saved in an exotic color profile. Try re-saving it in an image editor.",
    retryable: true,
  },
  IMAGE_CAPACITY_EXCEEDED: {
    title: "Image Capacity Exceeded",
    message: "The payload exceeds the lossless spatial embedding budget of this image.",
    hint: "Choose an image with larger pixel dimensions (width × height) or shorten your message.",
    retryable: false,
  },
  IMAGE_EMBED_FAILED: {
    title: "Image Embedding Failed",
    message: "An unexpected error occurred while weaving the payload into the image pixels.",
    hint: "Please try again or try with a different image cover.",
    retryable: true,
  },
  IMAGE_NO_PAYLOAD_FOUND: {
    title: "No Hidden Data Detected",
    message: "No HSTG container or recognizable steganographic payload was found in this image.",
    hint: "Make sure you uploaded the stego image created by Harpocrates, not the original unmarked cover.",
    retryable: false,
  },

  // --- Decode & Recovery ---
  DECODE_NO_PAYLOAD: {
    title: "No Hidden Data Found",
    message: "The instrument could not detect an HSTG container header in this carrier.",
    hint: "Verify you selected the encoded file, not the original cover.",
    retryable: false,
  },
  DECODE_RECOVERY_FAILED: {
    title: "Payload Recovery Failed",
    message: "Unable to reconstruct the hidden payload from this carrier.",
    hint: "The file may have been re-encoded by a messaging app (e.g. WhatsApp standard compression) or corrupted.",
    retryable: true,
  },
  wrong_password: {
    title: "Incorrect Password / Key",
    message: "The payload could not be decrypted with the provided password.",
    hint: "Double-check the password or passphrase you entered. If the payload was encoded without encryption, leave the password field blank.",
    retryable: true,
  },
  corrupted: {
    title: "Corrupted Carrier Data",
    message: "The carrier file appears damaged or incomplete.",
    hint: "Check that the file was downloaded completely without truncation.",
    retryable: false,
  },
  COVER_DIMENSIONS_MISSING: {
    title: "Image Dimensions Unavailable",
    message: "Could not determine the dimensions of this image for in-browser embedding.",
    hint: "Try selecting the image again or converting it to a standard PNG or JPEG.",
    retryable: true,
  },
  FILE_REJECTED: {
    title: "File Not Accepted",
    message: "The selected file is not acceptable for this step.",
    hint: "Please select an accepted file format.",
    retryable: false,
  },
  ABORTED: {
    title: "Operation Cancelled",
    message: "The operation was cancelled by a newer request or user action.",
    retryable: false,
  },
  NETWORK_ERROR: {
    title: "Network Connection Failed",
    message: "Could not connect to the Harpocrates backend server.",
    hint: "Ensure the backend server is running and accessible.",
    retryable: true,
  },
  INTERNAL_ERROR: {
    title: "Internal Engine Error",
    message: "An unexpected error occurred in the steganography pipeline.",
    hint: "Please retry the operation or check server logs if self-hosting.",
    retryable: true,
  },
};

/**
 * Format any thrown error into user-facing title, explanation, and actionability hint.
 */
export function formatStegoError(err: unknown): FormattedError {
  if (err instanceof StegoApiError) {
    const code = err.code ?? (err.status === 0 ? "NETWORK_ERROR" : undefined);
    if (code && ERROR_MAP[code]) {
      const entry = ERROR_MAP[code];
      return {
        title: entry.title,
        message: err.message || entry.message,
        actionableHint: entry.hint,
        isRetryable: entry.retryable ?? false,
      };
    }

    // Inspect message text for password/decrypt keywords if code was generic
    const msg = (err.message || "").toLowerCase();
    if (msg.includes("password") || msg.includes("key") || msg.includes("decrypt")) {
      const entry = ERROR_MAP.wrong_password;
      return {
        title: entry.title,
        message: err.message || entry.message,
        actionableHint: entry.hint,
        isRetryable: true,
      };
    }

    if (msg.includes("network") || msg.includes("failed to fetch") || msg.includes("load failed")) {
      const entry = ERROR_MAP.NETWORK_ERROR;
      return {
        title: entry.title,
        message: "Could not reach the steganography server. Please ensure the backend is running.",
        actionableHint: entry.hint,
        isRetryable: true,
      };
    }

    return {
      title: "Operation Failed",
      message: err.message || "An unexpected error occurred.",
      actionableHint: "Please check your inputs and try again.",
      isRetryable: true,
    };
  }

  if (err instanceof Error) {
    const msg = err.message.toLowerCase();
    if (msg.includes("network") || msg.includes("failed to fetch") || msg.includes("load failed")) {
      const entry = ERROR_MAP.NETWORK_ERROR;
      return {
        title: entry.title,
        message: "Could not connect to the server.",
        actionableHint: entry.hint,
        isRetryable: true,
      };
    }
    return {
      title: "Operation Failed",
      message: err.message,
      actionableHint: "Please verify the selected files and try again.",
      isRetryable: true,
    };
  }

  return {
    title: "Unexpected Error",
    message: String(err) || "Something went wrong.",
    actionableHint: "Please try again.",
    isRetryable: true,
  };
}
